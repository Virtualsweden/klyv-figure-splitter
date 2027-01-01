# Klyv

A Blender add-on that splits any 3D model into printable parts, with pegs and matching holes at every joint. It can also find head, arms and legs on standing figures, and the neck and pin on busts.

![A detailed pilot bust in Blender, split by Klyv into head, body and base, each in its own colour](docs/bust.webp)

*A bust split into three parts: head, body and base. The Klyv panel is on the right. Sculpt by [vsmodels.se](https://vsmodels.se).*

Made for Blender **5.3**.

Klyv is free. If it saves you time, a small donation helps keep it going: **[Donate with PayPal](https://www.paypal.com/donate/?hosted_button_id=F3PD9DGKTQ7RC)**

## Install

1. Download [**klyv.zip**](https://github.com/Virtualsweden/klyv-figure-splitter/raw/main/dist/klyv.zip). Do not unzip it.
2. In Blender: **Edit → Preferences → Add-ons**, open the arrow menu at the top right and choose **Install from Disk…**
3. Press **N** in the 3D view and open the **Klyv** tab.

If Blender says **File is not a zip file**, a web page was saved instead of the add-on. Delete the file and download it again with the link above. Restart Blender after updating.

## Language

Klyv follows the language chosen in Blender, under **Edit → Preferences → Interface → Language**. It speaks English and Swedish; every other language gets English. Cuts and parts keep the names they got when they were made.

## Use

The panel shows one step at a time.

1. **Model** – click your object and press **Use …**. Set its printed height and your printer under **Size and printer**.
2. **Cuts** – say what it is and press **Suggest cuts**:
   - **Any model** cuts where the model narrows. **Number of parts** sets how many parts it may give.
   - **Figure** finds head, arms and legs. Move the cuts with the sliders (0 % = shoulder or hip, 50 % = around the elbow or knee).
   - **Bust** makes one clean cut at the neck, and one where the pin from the base meets the body.
3. **Connectors** – peg, loose dowel, magnet, ball joint or none. Sizes are chosen for you. Untick **Automatic size** to set width and depth yourself, or click a cut under **Size for each cut** to give it its own size and number of connectors. This works for magnets too, and also after cutting: change the size and press **Cut again**. After cutting, the sizes used are listed.
4. **Cut and export** – press **Cut model**, rename the parts if you like, then press **Export STL** and choose a folder. Each part becomes its own file. The original is kept, hidden. **Back to the cuts** undoes it.

To cut by hand, **Click** places a cut around the model where you click, **Around** cuts along a line you draw on the surface, and **Lasso** turns whatever you circle into its own part. **More cutting tools** has straight lines, free seams, planes and splitting to the printer volume.

**Follow an edge** makes a cut exactly along a crease or an edge, such as where the neck meets the collar:

1. Click the crease where you can see it, not the rim of a collar in front of it. The line is followed all the way around. Blue parts are guesses, where no clear crease was found.
2. Turn the model and check the line. Click where it should pass instead, if needed.
3. Press Enter. Backspace undoes the last click.

**Around** lets you turn the view while you draw:

1. Drag or click on the model.
2. Turn the view with the middle mouse button, Alt and drag (if **Emulate 3 Button Mouse** is on), or the axis ball in the corner. Then carry on; gaps are filled in along the surface.
3. End at the white starting point, or press Enter. Backspace undoes the last stroke.

## Good to know

- A closed ring needs two cuts before anything comes loose.
- **Figure** and **Bust** need the model upright, with Z up. If the legs are joined, for example by a long coat or a base, the leg cuts can end up too low or be missing. Use **Click** there.
- Heavy models take time: about 25 seconds for 256,000 faces. Simplify models with millions of faces first.

## Develop

| Path | Contents |
| --- | --- |
| `klyv/` | Source, with English texts |
| `klyv/lang.py` | Translations |
| `klyv/figure.py` | Finds head, arms and legs |
| `klyv/bust.py` | Finds the neck and the pin of a bust |
| `klyv/loop.py` | Cuts along a line drawn around the model |
| `klyv/ridge.py` | Follows a crease or an edge and cuts exactly on it |
| `klyv/core.py` | Cutting, capping and connectors |
| `klyv/auto.py` | Natural seams, and moving a cut along the model |
| `build.py` | Builds `dist/klyv.zip` and checks that every text is translated |
| `tests/` | Scripts that run without a window |

```sh
python build.py
pip install bpy==5.3.1        # needs Python 3.13
python tests/t_pegs.py        # 54 figures, checks every peg and hole
```

## Licence

GPL-3.0, see [LICENSE](LICENSE).
