# Jashore Phase 1 — Start Here

## What this package is

This is a **playable Phase 1 browser prototype** of an original Jashore open-world game. It includes on-foot exploration, an original procedural car, arcade driving/physics, collision response, a third-person chase camera, the supplied OSM-derived Jashore map/data, and the existing photography missions.

It is **not** an exact GTA4 copy. GTA4-inspired presentation is the target; exact GTA4 graphics/assets/physics and a guaranteed FPS on your laptop are not promised. The next phase will refine the visuals and performance on the actual i5-7th-gen / 8 GB RAM / GTX 730 computer.

## Windows: from zero to running

1. **Get Node.js LTS.** Open <https://nodejs.org/en/download/>, choose the Windows LTS installer, and install it with the default options. An internet connection is needed for this step and for the first dependency installation.
2. **Check the installation.** Open Command Prompt and run `node -v` and `npm -v`. Both should print a version.
3. **Download and extract the game ZIP.** Extract **all** files into this exact folder:

   ```text
   C:\JashoreGame
   ```

   Do not extract only `src` or only `public`. The folder must contain `START.bat`, `index.html`, `package.json`, `src`, and `public`.
4. **Start the game.** Open `C:\JashoreGame` in File Explorer and double-click `START.bat`.
5. On the first run, the script runs `npm ci` to install the locked dependencies. Wait for it to finish. Then open <http://localhost:5173> in Chrome, Edge, or another WebGL-capable browser.
6. Click **Enter Jashore**. Walk near the red car and press **C** to drive.

To stop the game, press **Ctrl+C** in the black `START.bat` window.

## macOS or Linux

1. Install Node.js LTS from <https://nodejs.org/en/download/>.
2. Extract the ZIP into a folder such as `~/JashoreGame`.
3. Open Terminal in that folder and run:

   ```bash
   bash START.sh
   ```

4. Open <http://localhost:5173> and click **Enter Jashore**.

## Controls

| Key | On foot | Driving |
| --- | --- | --- |
| W/A/S/D or arrows | Move | Accelerate/brake/reverse and steer |
| Shift | Sprint | Handbrake |
| C | Enter the nearby car | Exit the car |
| Space | Photo capture | Handbrake |
| Drag | Look around | Orbit the chase camera |
| Mouse wheel | Zoom in orbit/satellite views | Adjust chase distance |
| O / V | Orbit / satellite camera | Same camera modes |
| P | Photography mode | Exit the car first |
| M / B / H | Map / album / help | Same panels |

## Important files and folders

```text
START.bat / START.sh       one-command launcher
index.html                game page
package.json              app dependencies and scripts
package-lock.json         locked dependency versions
src/                      separately named game/code modules
public/data/              compact fallback map/data
public/full-data/         complete browser-ready Jashore extract
PHASE1_SETUP.md           this guide
```

The app automatically uses `public/full-data` when its manifest is present and otherwise uses the compact fallback. Keep both folders together. OSM data is © OpenStreetMap contributors, ODbL 1.0; heights and small details are estimates, not survey-accurate facts.

## Troubleshooting

- **Node/npm not found:** install Node.js LTS, close and reopen Command Prompt/Terminal, then run the launcher again.
- **Port 5173 already in use:** close the other game/server window. The launcher uses `--strictPort` so it reports the problem instead of silently opening a different address.
- **Black screen or WebGL error:** update the graphics driver and try a current Chrome/Edge browser. The exact GTX 730 variant, VRAM, and driver are not known here, so hardware performance cannot be certified in advance.
- **Slow graphics:** open Help and choose **Performance**, or use the Graphics button on wider screens. Performance mode disables shadows and detailed extras; Balanced is the middle option.
- **Missing map data:** confirm that both `public/data` and `public/full-data` were extracted with their original folder names.

## Phase boundary

This ZIP is the **Phase 1 playable prototype package**, not the final visual-polish release. The final beginner PDF, refined visuals, and laptop-specific performance tuning belong to the next approved phase.
