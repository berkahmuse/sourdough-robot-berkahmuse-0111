# Loaf Achieved: A Flour-Dusted Robot's First Sourdough

![make.fun](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7.svg) ![rank](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/berkahmuse/sourdough-robot-berkahmuse-0111/rank.svg) ![reward](https://make.fun/badge/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7/berkahmuse/sourdough-robot-berkahmuse-0111/reward.svg)

Entry for the make.fun bounty
[Loaf Achieved: A Flour-Dusted Robot's First Sourdough](https://make.fun/c/u-bryanphan-loaf-achieved-a-flour-dusted-robot-s-fd7d35c7).

A tiny, earnest teal kitchen robot — apron and face dusted white with flour,
one glowing eye squinting with pride — hoists a hilariously lopsided
sourdough loaf on a tilted board. The loaf sags and droops over the right
edge, flour flying, in warm late-afternoon window light.

![entry](entry.png)

## Run

Pure Python standard library, no dependencies:

```sh
python3 main.py            # writes /output/entry.png
python3 main.py entry.png  # or an explicit output path
```

`main.py` is a small vector rasterizer (ellipses, polygons, capsules,
beziers, radial glows) that draws the scene at 2x supersampling, box
downscales to 1024x1024, and writes the PNG with `zlib` + `struct`.
Deterministic: fixed seed, byte-identical output on every run (~18 s).

## License

MIT — see [LICENSE](LICENSE).
