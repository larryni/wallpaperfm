# wallpaperfm

Make desktop wallpapers from the album covers in your [last.fm](https://www.last.fm) profile.

This is a port of [Koant's wallpaperfm.py](https://github.com/Koantig/wallpaperfm) (2008–2010) to Python 3, Pillow and the current last.fm API. The original no longer runs: it was Python 2 only, and the last.fm 1.0 feed it read was shut down years ago.

## Modes

- **tile**: a grid of your top album covers, shuffled, or in chart order with `-w`.
- **glass**: one row of your top albums across the middle, each with a fading reflection underneath.
- **collage**: covers with soft, faded edges scattered at random and layered over several passes.

The final image is darkened (`-O`, 80% by default) so desktop icons stay readable.

## Setup

> [!IMPORTANT]
> Since 1 December 2026, last.fm requires a **Pro subscription** on the account that owns an API key, both to create a key and to call any method other than scrobbling ([announcement](https://support.last.fm/t/api-keys-will-require-pro-from-1st-december/121030), [update](https://support.last.fm/t/api-update-pro-will-not-be-required-to-use-scrobbling-methods/121188)). This script reads your top albums, so it needs a key from a Pro account. Once a chart is cached, `-l` remakes wallpapers from it without calling the API.

1. Get a last.fm API key at <https://www.last.fm/api/account/create>.
   Any application name works, and the callback URL can be left empty.
2. Run the script with [uv](https://docs.astral.sh/uv/), which installs Pillow automatically:

   ```bash
   export LASTFM_API_KEY=your_key
   ./wallpaperfm.py -u your_lastfm_username
   ```

   Without uv, install Pillow yourself (`pip install Pillow`) and run `python3 wallpaperfm.py ...`.

The image is saved as `<username>.jpg` in the current folder, unless you name it with `-f`.

## Examples

```bash
# 2560x1440 collage of the last 12 months
./wallpaperfm.py -u your_username -m collage -i 2560x1440 -t 12month

# your 9 top albums with reflections, at full brightness
./wallpaperfm.py -u your_username -m glass -n 9 -O 100

# tiles in chart order, most played at the top left
./wallpaperfm.py -u your_username -m tile -w -a 160

# remake the image from the cache without contacting last.fm
./wallpaperfm.py -u your_username -m collage -l
```

## Options

| Switch | Default | Meaning |
|---|---|---|
| `-u`, `--Username` | (required) | your last.fm username |
| `-k`, `--ApiKey` | `$LASTFM_API_KEY` | last.fm API key |
| `-m`, `--Mode` | `tile` | `tile`, `glass` or `collage` |
| `-t`, `--Past` | `overall` | `overall`, `7day`, `1month`, `3month`, `6month` or `12month` |
| `-i`, `--ImageSize` | `1280x1024` | size of the final image |
| `-c`, `--CanvasSize` | image size | area the covers fill, centred, with black margins around it |
| `-O`, `--FinalOpacity` | `80` | brightness of the final image, 0–100 |
| `-f`, `--Filename` | username | output file; `.jpg` is added unless it ends in `.jpg`, `.png`, `.webp` or `.bmp` |
| `-e`, `--Cache` | `wpcache` | folder for the downloaded chart and covers |
| `-l`, `--Local` | | use the cached chart instead of contacting last.fm |
| `-x`, `--ExcludedList` | | cover URLs to skip, comma separated |

**tile:** `-a` cover size [130], `-s` space between covers [5], `-w` chart order instead of shuffled.
**glass:** `-n` number of albums [7], `-r` starting opacity of the reflection [40], `-d` where it fades out, in % of the cover [75].
**collage:** `-a` cover size [250], `-n` number of albums [50], `-o` cover opacity [90], `-g` width of the faded edge, in % [15], `-p` passes [4].

Run `./wallpaperfm.py -h` for the full help.

## Credits and licence

Original script by Koant ([last.fm/user/Koant](https://www.last.fm/user/Koant)), released under the GPL. The sort option is based on an idea from the [Darkside73 fork](https://github.com/Darkside73/wallpaperfm). This port is distributed under the GNU General Public License v3; see [LICENSE](LICENSE).
