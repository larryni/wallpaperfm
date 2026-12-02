#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.8"
# dependencies = ["Pillow"]
# ///
"""
Wallpaperfm.py generates desktop wallpapers from your last.fm music profile.

Originally by Koant (http://www.last.fm/user/Koant), 2008-2010, GPL.
Ported to Python 3, Pillow and the last.fm API 2.0. Distributed under the GPL v3, see LICENSE.

Requirements:
  . Python 3 and Pillow (pip install Pillow), or just run it with `uv run wallpaperfm.py ...`
  . a last.fm API key (free: https://www.last.fm/api/account/create), passed with -k
    or the LASTFM_API_KEY environment variable
  . an active internet connection (or a cache made by an earlier run, with -l)
"""

__author__ = 'Koant (http://www.last.fm/user/Koant)'
__version__ = '2.0'
__copyright__ = 'Copyright (c) 2008 Koant'
__license__ = 'GPL'

import argparse
import json
import math
import os
import random
import sys
import urllib.error
import urllib.parse
import urllib.request

try:
    from PIL import Image, ImageDraw
except ImportError:
    sys.exit("wallpaperfm.py needs Pillow. Run it with `uv run wallpaperfm.py ...`, or install it: pip install Pillow")

API_ROOT = 'https://ws.audioscrobbler.com/2.0/'
USER_AGENT = 'wallpaperfm/' + __version__
PERIODS = ('overall', '7day', '1month', '3month', '6month', '12month')

# Placeholder images last.fm serves for albums without a cover.
DEFAULT_EXCLUDED = [
    'http://cdn.last.fm/depth/catalogue/noimage/cover_med.gif',
    'http://cdn.last.fm/flatness/catalogue/noimage/2/default_album_medium.png',
    'http://userserve-ak.last.fm/serve/174s/32868291.png',
]
PLACEHOLDER_IDS = ('2a96cbd8b46e442fc41c2b86b821562f',)  # the grey star


def fail(*lines):
    print('#' * 20)
    for line in lines:
        print(line)
    print('#' * 20)
    sys.exit(1)


##############################
## Command line
##############################
EPILOG = """Quick examples
--------------
  wallpaperfm.py -m tile -u your_lastfm_username     all your favorite albums tiled up in a random order.
  wallpaperfm.py -m glass -u your_lastfm_username    your top albums in a row, with a glassy reflection.
  wallpaperfm.py -m collage -u your_lastfm_username  a random collage of your favorite albums.

Mode-specific switches
  tile:    -a AlbumSize [130], -s Interspace [5], -w Sort
  glass:   -n AlbumNumber [7], -d EndPoint [75], -r Offset [40]
  collage: -a AlbumSize [250], -o AlbumOpacity [90], -n AlbumNumber [50],
           -g GradientSize [15], -p Passes [4]
"""


def getSize(s):
    """ Turns '300x400' into (300,400) """
    try:
        x, y = (int(item) for item in s.lower().split('x'))
    except ValueError:
        raise argparse.ArgumentTypeError("expected WIDTHxHEIGHT, e.g. 1920x1080, got %r" % s)
    return (x, y)


def getParameters(argv=None):
    """ Get parameters from the command line """
    p = argparse.ArgumentParser(
        prog='wallpaperfm.py',
        description='Generates desktop wallpapers from your last.fm musical profile.',
        epilog=EPILOG, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = p.add_argument_group('global switches')
    g.add_argument('-m', '--Mode', default='tile', type=str.lower, choices=('tile', 'glass', 'collage'),
                   help='[tile] one of tile, glass or collage.')
    g.add_argument('-u', '--Username', required=True, help='your last.fm username.')
    g.add_argument('-k', '--ApiKey', default=os.environ.get('LASTFM_API_KEY', ''),
                   help='last.fm API key. Defaults to the LASTFM_API_KEY environment variable.')
    g.add_argument('-f', '--Filename', default='',
                   help='where the image is saved. Username by default. ".jpg" is added unless it has an image extension.')
    g.add_argument('-t', '--Past', default='overall', choices=PERIODS,
                   help='[overall] how far back the profile should go.')
    g.add_argument('-O', '--FinalOpacity', type=int, default=80, help='[80] brightness of the final image, from 0 to 100.')
    g.add_argument('-i', '--ImageSize', type=getSize, default=(1280, 1024), help='[1280x1024] size of the final image.')
    g.add_argument('-c', '--CanvasSize', type=getSize, default=None, help='size of the canvas. = image size by default.')
    g.add_argument('-e', '--Cache', default='wpcache', help='[wpcache] path to the cache.')
    g.add_argument('-x', '--ExcludedList', default='', help='excluded cover urls, comma separated.')
    g.add_argument('-l', '--Local', action='store_true',
                   help='use the cached copy of the charts. Ideal offline, or to be kind to the last.fm servers.')

    s = p.add_argument_group('mode-specific switches')
    s.add_argument('-a', '--AlbumSize', type=int, help='size of the albums, in pixels (tile [130], collage [250]).')
    s.add_argument('-s', '--Interspace', type=int, default=5, help='[5] space between tiles, in pixels (tile).')
    s.add_argument('-w', '--Sort', action='store_true',
                   help='lay the albums out by popularity, most played at the top left, instead of shuffling them (tile).')
    s.add_argument('-n', '--AlbumNumber', type=int, help='number of albums to show (glass [7], collage [50]).')
    s.add_argument('-d', '--EndPoint', type=int, default=75,
                   help='[75] where the reflection ends, in %% of the album size (glass).')
    s.add_argument('-r', '--Offset', type=int, default=40, help='[40] starting opacity of the reflection (glass).')
    s.add_argument('-o', '--AlbumOpacity', type=int, default=90, help='[90] maximum opacity of each album, 0-100 (collage).')
    s.add_argument('-g', '--GradientSize', type=int, default=15,
                   help='[15] portion of the album in the gradient, 0-100 (collage).')
    s.add_argument('-p', '--Passes', type=int, default=4, help='[4] number of iterations of the algorithm (collage).')

    a = p.parse_args(argv)

    excluded = list(DEFAULT_EXCLUDED)
    if a.ExcludedList:
        excluded.extend(u for u in a.ExcludedList.split(',') if u)

    Profile = {'Username': a.Username, 'ApiKey': a.ApiKey, 'Past': a.Past, 'cache': a.Cache,
               'ExcludedList': excluded, 'Limit': 50, 'Local': a.Local}
    Common = {'ImageSize': a.ImageSize, 'CanvasSize': a.CanvasSize or a.ImageSize,
              'FinalOpacity': a.FinalOpacity}
    Tile = dict(Common, AlbumSize=a.AlbumSize or 130, Interspace=a.Interspace, Sort=a.Sort)
    Glass = dict(Common, AlbumNumber=a.AlbumNumber or 7, Offset=a.Offset, EndPoint=a.EndPoint)
    Collage = dict(Common, AlbumSize=a.AlbumSize or 250, AlbumNumber=a.AlbumNumber or 50,
                   AlbumOpacity=a.AlbumOpacity, GradientSize=a.GradientSize, Passes=a.Passes)

    Filename = a.Filename or a.Username
    if os.path.splitext(Filename)[1].lower() not in ('.jpg', '.jpeg', '.png', '.webp', '.bmp'):
        Filename += '.jpg'

    if not a.Local and not a.ApiKey:
        p.error('a last.fm API key is required: pass -k KEY or set LASTFM_API_KEY '
                '(get one at https://www.last.fm/api/account/create), or use -l with an existing cache.')

    return {'Filename': Filename, 'Mode': a.Mode, 'Profile': Profile,
            'tile': Tile, 'glass': Glass, 'collage': Collage}


##############################
## Parse and download the files
##############################
def makeFilename(url):
    """ Turns the url into a filename by replacing possibly annoying characters by _ """
    url = url.split('://', 1)[-1]  # remove 'http://' or 'https://'
    for c in ['/', ':', '?', '#', '&', '%']:
        url = url.replace(c, '_')
    return url


def download(url, filename):
    """ download the binary file at url """
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as instream, open(filename, 'wb') as outfile:
        while True:
            chunk = instream.read(65536)
            if not chunk:
                break
            outfile.write(chunk)


def IsImageFile(imfile):
    """ Make sure the file is an image, and not a 404. """
    try:
        with Image.open(imfile) as i:
            i.verify()
        return True
    except Exception:
        return False


def coverUrl(album):
    """ Largest cover url of an album from the API answer, or '' """
    images = {img.get('size'): img.get('#text', '') for img in album.get('image', [])}
    for size in ('mega', 'extralarge', 'large', 'medium', 'small'):
        if images.get(size):
            return images[size]
    return ''


def getAlbumCovers(Username='Koant', ApiKey='', Past='overall', cache='wpcache',
                   ExcludedList=DEFAULT_EXCLUDED, Limit=50, Local=False):
    """ download album covers if necessary """
    chartfile = os.path.join(cache, 'charts_' + Username + '.json')

    # make cache if doesn't exist
    if not os.path.exists(cache):
        print("cache directory (" + cache + ") doesn't exist. I'm creating it.")
        os.makedirs(cache)

    # Make a local copy of the charts
    if not Local:
        query = urllib.parse.urlencode({'method': 'user.gettopalbums', 'user': Username, 'period': Past,
                                        'limit': Limit, 'api_key': ApiKey, 'format': 'json'})
        print("Downloading the top albums of " + Username + " (" + Past + ")")
        try:
            download(API_ROOT + '?' + query, chartfile + '.tmp')
            os.replace(chartfile + '.tmp', chartfile)
        except Exception as err:
            if os.path.exists(chartfile + '.tmp'):
                os.remove(chartfile + '.tmp')
            if isinstance(err, urllib.error.HTTPError):  # last.fm explains errors in a JSON body
                try:
                    answer = json.loads(err.read())
                except Exception:
                    answer = {}
                if 'error' in answer:
                    fail("last.fm answered: " + str(answer.get('message', answer['error'])),
                         "Check your username and API key. Since December 2026, last.fm only answers",
                         "keys whose owner has a Pro subscription (scrobbling aside).")
            print('#' * 20)
            print("I couldn't download the profile (" + str(err) + ").")
            print("Falling back on the local copy, if there is one.")
            print('#' * 20)
    else:
        print("Reading from local copy:  ", chartfile)

    # Parse image urls
    print("Parsing...")
    try:
        with open(chartfile, 'rb') as data:
            charts = json.load(data)
    except Exception:
        fail("Error while reading your profile. There is no usable copy of it in the cache.")
    if 'error' in charts:
        fail("last.fm answered: " + str(charts.get('message', charts['error'])),
             "Check your username and API key. Since December 2026, last.fm only answers",
             "keys whose owner has a Pro subscription (scrobbling aside).")

    albums = charts.get('topalbums', {}).get('album', [])
    if isinstance(albums, dict):  # a single album isn't wrapped in a list
        albums = [albums]
    filelist = [coverUrl(album) for album in albums]

    # Exclude missing covers, placeholders and covers from the ExcludedList
    filelist = [u for u in filelist
                if u and u not in ExcludedList and not any(p in u for p in PLACEHOLDER_IDS)]

    # Stop if charts are empty
    if len(filelist) == 0:
        fail("Your charts are empty (or none of your albums has a cover). I can't proceed.")

    # download covers only if not available in the cache
    for url in filelist:
        imfile = os.path.join(cache, makeFilename(url))
        if not os.path.exists(imfile):
            print("\tDownloading ", url)
            try:
                download(url, imfile)
            except Exception as err:
                print("\tcouldn't download it (" + str(err) + "), skipping.")

    filelist = [os.path.join(cache, makeFilename(u)) for u in filelist]
    filelist = [imfile for imfile in filelist if os.path.exists(imfile) and IsImageFile(imfile)]
    if len(filelist) == 0:
        fail("None of your album covers could be downloaded. I can't proceed.")
    filelist.reverse()  # changed on 02Aug2010
    return filelist


def openCover(imfile, size):
    """ open a cover, make it a square of the given size """
    try:
        with Image.open(imfile) as im:
            return im.convert('RGB').resize((size, size), Image.LANCZOS)
    except Exception as err:
        fail(str(err), "I couldn't read that file: " + imfile,
             "You might want to exclude its corresponding URL with -x because it probably doesn't point to an image.")


def darken(image, FinalOpacity):
    return image.point(lambda i: FinalOpacity * i // 100)


##############################
## Tile
##############################
def Tile(Profile, ImageSize=(1280, 1024), CanvasSize=(1280, 1024), AlbumSize=130, FinalOpacity=30, Interspace=5,
         Sort=False):
    """ produce a tiling of albums covers, shuffled or by popularity (Sort) """
    imagex, imagey = ImageSize
    canvasx, canvasy = CanvasSize

    offsetx = (imagex - canvasx) // 2
    offsety = (imagey - canvasy) // 2

    # number of albums on rows and columns
    nx = (canvasx - Interspace) // (AlbumSize + Interspace)
    ny = (canvasy - Interspace) // (AlbumSize + Interspace)
    if nx < 1 or ny < 1:
        fail("The albums are too big for the canvas. Try a smaller -a.")

    # number of images to download
    Profile['Limit'] = ny * nx + 5  # some extra in case of missing covers

    filelist = getAlbumCovers(**Profile)
    covers = {}  # each cover is resized once

    background = Image.new('RGB', (imagex, imagey), 0)

    filelist2 = list()
    posy = -AlbumSize + (canvasy - ny * (AlbumSize + Interspace) - Interspace) // 2
    for j in range(0, ny):
        posx, posy = (-AlbumSize + (canvasx - nx * (AlbumSize + Interspace) - Interspace) // 2,
                      posy + Interspace + AlbumSize)  # location of album in the canvas
        for i in range(0, nx):
            posx = posx + Interspace + AlbumSize
            if len(filelist2) == 0:  # better than random.choice() (minimises risk of doubles and goes through the whole list)
                filelist2 = list(filelist)  # least played first, so pop() takes the most played
                if not Sort:
                    random.shuffle(filelist2)
            imfile = filelist2.pop()
            if imfile not in covers:
                covers[imfile] = openCover(imfile, AlbumSize)
            background.paste(covers[imfile], (posx + offsetx, posy + offsety))

    return darken(background, FinalOpacity)


##############################
## Glassy wallpaper
##############################
def makeGlassMask(ImageSize, Offset=50, EndPoint=75):
    """ Make mask for the glassy wallpaper: a linear gradient from Offset% opacity to 0 at EndPoint% """
    mask = Image.new('L', ImageSize, 0)
    di = ImageDraw.Draw(mask)
    sizex, sizey = ImageSize

    end = max(1, EndPoint * sizey // 100)
    start = 255 * Offset // 100
    for i in range(0, min(end, sizey)):
        di.line((0, i, sizex, i), start - start * i // end)
    return mask


def Glass(Profile, ImageSize=(1280, 1024), CanvasSize=(1280, 1024), AlbumNumber=7, FinalOpacity=100, Offset=50, EndPoint=75):
    """ Make a glassy wallpaper from album covers """
    Profile['Limit'] = max(Profile['Limit'], AlbumNumber + 5)

    filelist = getAlbumCovers(**Profile)
    if len(filelist) < AlbumNumber:
        print("Only %d albums with a cover are available, showing them all." % len(filelist))
        AlbumNumber = len(filelist)

    imagex, imagey = ImageSize
    canvasx, canvasy = CanvasSize

    offsetx = (imagex - canvasx) // 2
    offsety = (imagey - canvasy) // 2

    background = Image.new('RGB', (imagex, imagey), 0)

    albumsize = canvasx // AlbumNumber
    mask = makeGlassMask((albumsize, albumsize), Offset, EndPoint)

    posx = (canvasx - AlbumNumber * albumsize) // 2 - albumsize

    for i in range(0, AlbumNumber):
        cover = openCover(filelist.pop(), albumsize)  # make it square, prettier
        posx, posy = (posx + albumsize, canvasy // 2 - albumsize)
        background.paste(cover, (posx + offsetx, posy + offsety))  # paste the album cover
        cover = cover.transpose(Image.FLIP_TOP_BOTTOM)  # turn it upside down
        background.paste(cover, (posx + offsetx, canvasy // 2 + offsety), mask)  # apply mask and paste

    return darken(background, FinalOpacity)


############################
## Collage
############################
def makeCollageMask(size, transparency, gradientsize):
    """ Opaque square whose edges fade out smoothly (a box blurred by a Gaussian) """
    sizex, sizey = size
    l = max(1, (gradientsize * sizex) // 100)
    c = (255 * transparency) / 100.0 / 4.0  # 4=normalizing constant from convolution
    s2 = 1 / (l * math.sqrt(2))
    # The mask is separable: v(i,j) = c * f(i) * f(j)
    fx = [math.erfc(s2 * (l - i)) - math.erfc(s2 * (sizex - l - i)) for i in range(sizex)]
    fy = [math.erfc(s2 * (l - j)) - math.erfc(s2 * (sizey - l - j)) for j in range(sizey)]
    data = bytes(max(0, min(255, int(c * a * b))) for b in fy for a in fx)
    return Image.frombytes('L', size, data)


def Collage(Profile, ImageSize=(1280, 1024), CanvasSize=(1280, 1024), AlbumNumber=50, AlbumSize=300,
            GradientSize=20, AlbumOpacity=70, Passes=4, FinalOpacity=70):
    """ make a collage of album covers """
    Profile['Limit'] = min(200, max(AlbumNumber, Profile['Limit']))

    filelist = getAlbumCovers(**Profile)

    imagex, imagey = ImageSize
    canvasx, canvasy = CanvasSize

    background = Image.new('RGB', (imagex, imagey), 0)
    mask = makeCollageMask((AlbumSize, AlbumSize), AlbumOpacity, GradientSize)
    covers = [openCover(imfile, AlbumSize) for imfile in filelist]
    print("Computing the collage...")
    for p in range(0, Passes):
        print("Pass ", p + 1, " of ", Passes)
        for cover in covers:
            posx = random.randint(0, max(0, canvasx - AlbumSize))
            posy = random.randint(0, max(0, canvasy - AlbumSize))
            background.paste(cover, (posx + (imagex - canvasx) // 2, posy + (imagey - canvasy) // 2), mask)

    return darken(background, FinalOpacity)


########################
## main
########################
MODES = {'tile': Tile, 'glass': Glass, 'collage': Collage}


def main(argv=None):
    param = getParameters(argv)
    print("")
    print("\tWallpaperfm.py is a python script that generates desktop wallpapers from your last.fm musical profile.")
    print("\tby Koant, http://www.last.fm/user/Koant")
    print("")

    mode = param['Mode']
    print("Mode: " + mode)
    print("\tImage will be saved as " + param['Filename'])
    for k, v in param[mode].items():
        print("\t" + k + ": " + str(v))
    image = MODES[mode](param['Profile'], **param[mode])

    image.save(param['Filename'], quality=92)
    print("Image saved as " + param['Filename'])


if __name__ == "__main__":
    main()
