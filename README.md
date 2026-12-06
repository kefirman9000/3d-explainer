# 3D Explainer

A Windows app that makes informational videos and YouTube Shorts with **moving 3D scenes**, natural narration and real pictures. It's the 3D sibling of [Stick Explainer](https://github.com/kefirman9000/stick-explainer).

**Topic, Wikipedia link, pasted article or your own script → Ollama writes the script and plans a 3D scene for every line → voices → animated 3D MP4 + subtitles + chapters + thumbnail + Shorts.**

The 3D is drawn by code on your PC: on your **graphics card** when it can, with smooth shading, real shadows and glow, or on the CPU when it can't. There's no Blender and nothing to license; everything in the kit is original and safe for monetized videos.

## Screenshots

| | |
|---|---|
| ![Easy tab](docs/screenshots/easy.png) | ![Scenes tab](docs/screenshots/scenes.png) |
| **★ Easy:** topic, format, voice, pictures, 2D/3D scenes, other languages, your own song | **2 Scenes:** every slide with its 3D preview, scene, picture search and 2D/3D look |
| ![Approve the scenes](docs/screenshots/approve_scenes.png) | ![Look tab](docs/screenshots/look.png) |
| **Approve the scenes:** keep, redo (as often as you like), go back, switch 2D/3D, edit | **4 Look:** headlines, music, real pictures, your 3D model library and the 3D kit |
| ![Render tab](docs/screenshots/render.png) | ![Script tab](docs/screenshots/script.png) |
| **5 Render:** resolution, renderer, camera cuts, depth of field, variety, motion blur, mood and more | **1 Script:** the AI writer, topic ideas and the script |
| ![Free asset packs](docs/screenshots/asset_packs.png) | ![Pictures](docs/screenshots/pictures.png) |
| **📦 Free asset packs:** download CC0 model packs into your library, see how many models are ready | **Pictures:** every slide with its photo, keep / no picture / next result, search right there, **＋ Add a photo** |

What comes out:

| | |
|---|---|
| ![Sunset, kinetic words](docs/screenshots/output_sunset_kinetic.png) | ![2D on a screen](docs/screenshots/output_2d_screen.png) |
| Sunset light from the words, kinetic 3D words, a presenter talking with the voice | Mixed: a 2D diagram on a screen in the 3D world |
| ![2D only](docs/screenshots/output_2d_only.png) | ![On the Moon](docs/screenshots/output_moon.png) |
| 2D only, in Stick Explainer's style | A 3D scene with a label |

## Getting started

1. Download the newest **3DExplainer-Windows-vX.zip** from [Releases](https://github.com/kefirman9000/3d-explainer/releases) (or the [`releases`](releases) folder) and unzip it anywhere.
2. Double-click **Start 3D Explainer.bat**. The first run installs Python, the app's parts and (if you say Y) Ollama. Later runs open straight away.
3. Type a topic, press **▶ Make my video**, and come back to a finished video in the `output` folder.

Later versions arrive through **Check for updates** in the app.

## The window

It looks and works like Stick Explainer, in light or dark mode (🌙 in the top bar):

- **Top bar:** New, Open, Save, Load sample, 🩺 Check my setup, 🌙 Dark / ☀ Light, 📝 Description, 🗂 Storyboard (every scene on one sheet; click one to edit it) and ⟳ Update.
- **Status strip:** Ollama and ComfyUI (running or stopped, with Start/Stop and Free GPU buttons), whether 3D is drawn on your graphics card or the CPU, 🔇 Stop sound and ⏹ Stop current job.
- **★ Easy:** type a topic, paste a link, an article or your own script, then pick what to make, how long (**Auto** lets the AI writer make it as long as the topic naturally needs: no padding, no rushing, 2 to 20 minutes, and with an article it follows how much material there is), a voice, the language, pictures (tick **Approve pictures** to check every one before the video is made) and music (or **🎵 Use my own song**), and press **🎬 Make my video**. *More options* has the audience, tone, look and transitions.
- **1 Script:** the Ollama model, topic ideas, and writing the script on its own.
- **2 Scenes:** every slide with a big 3D preview. Edit the narration, headline, 3D scene and picture search, or ask the AI for a new scene.
- **3 Voice:** every voice (filter by women, men, English US/UK, other languages, fun & characters, premium & cloned), reading style, speed, voice polish, a **signature voice** (blend two voices into your own), **voice cloning** (free, on your PC), your own **Mynah** voices (🐦, if you use [Mynah](https://github.com/kefirman9000/mynah) 1.3+; it starts in the background when needed), premium voices (**Load voices** with your key) and pronunciations. The ★ Easy tab has the same list: pick *Best picks* or any filter there (Santa is in Best picks and Fun & characters).
- **4 Look:** headlines and labels, music and sound, real pictures, your 3D model library, and the full 3D kit list.
- **5 Render:** resolution, fps, quality, renderer, transitions, Shorts, ComfyUI and the log.
- **Batch:** queue many videos and make them one after another.

## What it does

- **Four ways to start:** a topic (or **💡 Suggest topics**), a Wikipedia link or any web page, a pasted article, or your own script read as written (blank lines or `## Section` start new sections).
- **Three formats:**
  - **Long video** (any length; it's planned as an outline, then written section by section)
  - **Short** (vertical 1080×1920, under 60 seconds, a hook first, big word-by-word captions)
  - **Long video + Shorts cut from it** (each Short is re-rendered vertically, not just cropped)
- **Moving 3D scenes for every line.** The AI writer builds each scene from a kit:
  - **28 environments:** grass meadow, park, forest, jungle, farm, city by day or night, the Moon (with Earth in the sky), Mars, desert, Egypt, beach, ocean, underwater, snow, mountains, volcanic land, outer space, room, classroom, lab, office, savanna, ancient history, blueprint, and studios.
  - **150+ objects:**
    - **People:** man, woman, child, walker, runner, scientist, teacher, doctor, worker, astronaut, crowd
    - **Animals:** dog, cat, cow, horse, bird, fish, whale, elephant, penguin, dinosaur
    - **Vehicles:** car, bus, truck, train, plane, helicopter, ship, bicycle, rocket, lunar lander, satellite
    - **Buildings:** houses, skyscrapers, factory, castle, temple, pyramids, lighthouse, bridge, school, hospital
    - **Nature:** trees, pines, palms, cacti, flowers, grass, rocks, mountains, volcano, clouds, rain, lightning, fire
    - **Science:** atom, DNA, cell, virus, brain, lungs, heart, molecules, flask, microscope, telescope
    - **Space:** Earth, Moon, Sun, Mars, Jupiter, a ringed planet, black hole, comet
    - **Money and tech:** coins, cash, money bag, laptop, phone, chip, server, robot
    - **Symbols:** check, cross, warning, question mark, trophy, target, gears, arrows, and many more
  - **Motion everywhere:**
    - **The camera** orbits, pushes in, pulls out, rises, pans, swoops in, or takes low and overhead shots.
    - **Objects animate:** gears turn, people walk with swinging arms and legs, cars drive across, planes and birds fly by, rockets launch, flags wave, smoke rises, planets orbit.
    - **Things pop in** one after another, and labels fade in with pointer lines.
  - **Data and diagram scenes:**
    - 3D bar charts that grow, and 3D pie charts
    - a globe that turns to each country or city it highlights
    - timelines the camera travels along
    - layered cutaways (like Earth's layers) and pyramids
    - step-by-step processes
    - "1 in 4 people" crowds
    - the solar system
    - molecules
    - size comparisons
    - big-number and title cards
- **Timed to the narration:** things pop in when the narrator names them, rockets launch on "liftoff", bars rise as their labels are spoken, the globe turns to each country as it's mentioned, and timelines glide to each year.
- **Edited like a real video:** long lines get 2-3 camera shots (wide, a close-up of what's being talked about, another angle), and scenes flow together with whip pans and zoom-throughs (or fades, or cuts).
- **Depth of field on close-ups:** what the camera is looking at stays sharp and the background softly blurs, like a real lens (on the graphics card or the CPU; *Render* tab).
- **Variety:** no two scenes in a row look alike. Each slide gets a different camera move from the last two, a scene that would repeat in a plain studio gets another studio look, and one that would repeat in a place the story needs (the Moon, a forest…) gets a real picture instead, or at least a new angle (*Render* tab).
- **2D scenes too (Scenes on the ★ Easy tab):**
  - **3D only** (the default).
  - **Mixed:** most slides stay 3D. Steps, pyramids, timelines, maps of several places, "1 in 4" and ideas the 3D kit can only show as icons appear in 2D **on a big screen inside the 3D world** (at most 1 slide in 3, never two in a row).
  - **Photos only:** the whole video is real photos, full screen with a slow push-in, and no 3D. Pick how long **each photo** stays (3 to 20 seconds, 6 by default): a longer slide gets several photos that crossfade partway through, so the video never flicks through the same few pictures. No photo is used twice in a video; when a search runs dry, each photo just stays up longer, and a slide with no photo at all becomes a plain 2D slide. Every photo goes through the picture window if *Approve pictures* is on.
  - **2D only:** the whole video in Stick Explainer's style, with stick figures that talk and blink, icons, charts, diagrams and maps, using the same drawing code. Pick the **2D look** (Paper, Whiteboard, Chalkboard and more).
  - Set any slide to **2D** or **3D** yourself with *Look* in the Scenes tab. 👁 Preview shows it as it will look.
  - **⚡ Quick 2D draft:** the whole video in 2D at 720p in a fraction of the time, to check timing, voice and pictures before the full 3D render (saved as `…_draft`).
- **Tidy output folder:** once a video is made, its downloaded photos, cached clips and voice and music pieces are deleted (also for the other-language versions). The video, Shorts, subtitles, thumbnail, YouTube description, picture licenses and project file stay. A cancelled or failed render keeps them, so trying again picks up where it stopped. Turn it off in *Render › Extras*. **🧹 Free up space…** there clears what older videos left behind.
- **Approve the scenes first** (★ Easy, or ✅ Approve scenes in the Scenes tab): every scene with a preview. ⟳ **Redo** asks the AI writer for a different scene, as many times as you like, 🎲 **Idea** gives an offline one, ↶ goes back to an earlier try, ✎ edits it by hand, and *Look* switches it between 2D and 3D. The video is made when you press *Use these scenes*.
- **People talk with the narration:** the person in a scene gestures, turns and moves while the narrator is speaking, and rests during pauses.
- **Time of day and weather from the words:** outdoor scenes become dawn, sunset or night, and get rain, snow or fog when the line talks about it ("at midnight", "the storm", "a mysterious…"). The writer can also set `"time"` and `"weather"` in a scene.
- **Kinetic 3D words:** the most memorable line of each section (a number, "first", "biggest"…) gets its key words dropping in as solid 3D letters as they're spoken.
- **Other languages (🌍 Languages… on the ★ Easy tab):** the same video in Spanish, French, Hindi, German and more. Each is translated by the AI writer (narration, captions and every on-screen label), read by a voice for that language, and rendered with the same scenes and pictures into its own folder.
- **Objects behave like what they are**, built-in or from your downloaded packs (read from each model's name):
  - **Vehicles** drive in and idle with an engine shiver.
  - **Boats** rise in, then bob and roll.
  - **Aircraft and birds** swoop in and hover.
  - **Trees and plants** grow up and sway in a breeze.
  - **Coins, gems, trophies and chests** drop in, then turn and float like a showcase.
  - **Characters and animals** hop in and breathe.
  - **Signs, screens and flags** flip round.
  - **Buildings and rocks** rise and stay put.
- **Animation that feels filmed:**
  - Things arrive in their own way: heavy things drop in and bounce, buildings and trees grow out of the ground, signs and screens flip round, people and animals hop in, flying things swoop in.
  - Cars, walkers and planes speed up and slow down instead of moving at one speed. Things that cross the scene use a lane in front of everything else.
  - Nothing is perfectly still: people breathe and shift their weight, and objects turn a touch.
  - Water, snow and other moving places animate smoothly at any frame rate.
  - **Motion blur** on fast movement (graphics card), and some camera changes glide from shot to shot instead of cutting.
  - The light slowly sweeps across each scene, so shadows glide.
  - Labels draw themselves on (dot, pointer line, then the tag), big numbers count up, and chart values count up as the bars grow.
- **Effects:** confetti, sparks, sparkles, smoke, steam, dust, rain, snow, falling leaves or money, explosions, fireworks, bubbles, splashes and hearts.
- **Solid 3D text** for years, numbers and titles.
- **People that interact:** someone can walk over to someone else, point at things, talk with gestures, look at or wave at another object.
- **📦 Free asset packs, inside the app** (Look tab › 3D models): 28 free CC0 packs from Kenney, Quaternius and KayKit (cities, factories, cars, trains, boats, furniture, nature, farm animals, little people, food, space, castles, pirates, graveyards, fantasy towns, sci-fi and more). Press **⬇ Download** and the pack goes straight into your library, or tick several (☑ *Select all not installed*) and press **⬇ Download selected**, or **⬇ Download all**: they download one after another while you keep working, a pack that fails doesn't stop the rest, and **■ Stop** leaves the remaining ones ticked to carry on later. Every model is then checked, and the window shows how many are ready to use, so the AI writer can put them in scenes. **Install a zip I downloaded…** (or drop a .zip on the window) adds any other pack. Models can be .glb, .gltf or .obj.
  - **If a site won't hand it over:** a Kenney pack that kenney.nl refuses is fetched from Kenney's own upload on opengameart.org instead, and if both fail the window says why (refused, gone, offline…). *Open page* + *Install a zip I downloaded…* always works.
  - **Safe:** downloads come only over https from kenney.nl and opengameart.org, only .zip files, and only models, textures and text are unpacked. Programs, scripts and shortcuts in a zip are never unpacked, nothing is written outside the `models3d` folder, and nothing downloaded is ever run.
- **Free CC0 3D model library:** drop Kenney, Quaternius or Poly Pizza packs (.glb, .obj or whole .zip files) into the `models3d` folder. The AI writer can then use thousands more objects. With a free Poly Pizza API key, anything missing is searched for and downloaded automatically: CC0 only, unless you allow CC-BY, which is then credited for you.
- **Icons for everything else:** anything the kit and your library don't have ("gavel", "vote", "justice", "password", "wifi"…) is shown as a 3D sign with a matching icon from the 2,000+ [Lucide](https://lucide.dev) icons (ISC license, free for monetized videos), the same set Stick Explainer uses.
- **Real pictures**, from Wikimedia Commons, Openverse, **Pexels** and **Pixabay** (everyday photos: cities, people, work, gadgets, nature; each needs a free key), NASA, the **Library of Congress**, the Smithsonian, the Met, the **Art Institute of Chicago** and the **Cleveland Museum of Art**:
  - **Only free for monetized videos:** public domain, CC0 or CC BY (and CC BY-SA if you allow it), with logos and pictures of children skipped.
  - **On topic:** every picture has to be about the video's subject. NASA is only searched for space topics and the Met only for art and history, and one shared everyday word ("platform", "crew") is never enough. If the automatic search misses, type your own words: *Real picture search* in the Scenes tab, or the search box in the picture window. Your own words are searched exactly as typed.
  - **The picture window** (*Approve pictures* on the ★ Easy tab, or *Find a picture* in the Scenes tab): every slide down the left with its photo and a badge (✓ keep, ★ new pick, ✕ no picture). Click one to see it big with what the slide says, the source and the license page. **✓ Keep**, **✕ No picture** or **⟳ Next result**, or type your own words in the search box: the results show right there, and one click puts a photo on the slide. **＋ Add a photo** jumps to the next slide without one and starts the search (in Photos only it adds another photo to a slide that has some). Keys: ↑ ↓ change slide, Enter keeps and moves on, Delete takes the photo out, Ctrl+F searches.
  - **Credits are written for you:** they go in the YouTube description, in `picture_licenses.txt`, and (optionally) in the picture's corner.
  - **Where they come from:**
    - the AI writer picks photo moments
    - the topic's Wikipedia article provides its pictures
    - with **Lots**, plain slides get matching photos too
  - **How they're shown** (the *shown* option on the ★ Make tab):
    - **Full screen** with a slow zoom. Choose how it fits: the **whole picture on soft blurred edges** (the default), the **whole picture on black**, or **filling the screen** (the edges get cut off)
    - **In the 3D scene**, on an easel next to the 3D objects
    - **Mixed** (the default), which uses both
- **Optional ComfyUI:** tick a slide (or let the writer flag one) and that slide uses a picture from your own ComfyUI text-to-image workflow. Use it for things the kit can't show, like a famous painting or an exact landmark.
- **Voices** (the same line-up as Shelf Reader and Stick Explainer):
  - **Free and on your PC:** Kokoro (natural English and more) and Piper (15+ languages)
  - **Premium, with your own key:** OpenAI, ElevenLabs, Azure and Google
  - **Optional Chatterbox voice cloning:** run `install_voice_clone.bat`
  - **Extras:** narrator styles, speed, voice polish and ▶ previews
- **Music:** built-in tracks, **your own song**, or **🎹 Studio Lab** for new original music made for each video. The music ducks under the voice.
  - **Studio Lab genres:** 49 ready-made picks in the music list (lo-fi, jazz, cinematic, trailer, folk, country, Bollywood, samba, chiptune, horror, Christmas and more; *Auto* picks one from the topic), and **🎹 More genres…** to search all of your Studio Lab's genres (400+) and choose a mood.
  - **Your own song:** press **🎵 Use my own song…**, drop an mp3/wav/m4a/ogg/flac file anywhere on the window, or put songs in the `music` folder and pick them from the list. A short song loops to fit the video; every song fades out at the end.
- **Output:**
  - **Video:** MP4 at 720p, 1080p or 1440p, 24, 30 or 60 fps (NVIDIA NVENC when available), at -16 LUFS loudness
  - **Subtitles:** an `.srt` file, or burned into the video
  - **YouTube extras:** `youtube_description.txt` with chapters and credits, and a thumbnail
- **Edit scenes:** change any slide's narration, headline, 3D scene or picture search, **👁 Preview** a frame, ask the AI for a new scene idea, or reorder slides. Re-renders only redo the slides you changed.

## Speed

With a graphics card (OpenGL 3.3, any NVIDIA, AMD or Intel GPU from the last 10 years), frames are drawn on the GPU, several at once. Without one, they're drawn on all your CPU cores. **Check my setup** says which one is used, and why if the GPU isn't. On the GPU, a 10-minute 1080p video takes a few minutes to animate. On the CPU it's longer. For quick tests, set **Quality: draft** and **Resolution: 720p** in Settings.

## Tips

- The **3D kit** tab lists every scene type, environment, object, position, action and camera move. You can type them into a slide's scene in **Edit scenes**.
- Example scene:
  ```json
  {"type": "world", "env": "moon", "camera": "orbit", "objects": [
    {"model": "lander", "where": "center"},
    {"model": "astronaut", "where": "left", "action": "walk", "label": "Neil Armstrong"},
    {"model": "flag", "where": "right"}]}
  ```
- Bigger Ollama models (for example `qwen2.5:14b`) plan richer scenes. Pick one under **Settings › Model**.
- If something goes wrong, **Troubleshoot (shows errors).bat** opens the app with a console.

## Licences

- **Natural Earth** map data is public domain.
- **Real pictures** are only ones whose licence allows monetized use. Each is credited, and `picture_licenses.txt` lists them all.
