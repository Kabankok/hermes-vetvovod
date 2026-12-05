# Vetvovod

**English** · [Русский](README.ru.md)

Mind maps for Hermes Desktop with a branch-aware chat, sticky notes and a work plan.

Created by **Vladimir Kabanov** · [GitHub profile](https://github.com/Kabankok)

[Installation](#installation) · [Quick start](#quick-start) · [Working with maps](#working-with-maps) · [Data and privacy](#data-and-privacy)

![Vetvovod cover illustration showing a launch mind map and chat in a charcoal and orange workspace](docs/assets/hero.png)

[![A two-sided mind map with dependencies and sticky notes](docs/assets/mind-map.en.png)](docs/assets/mind-map.en.png)

*Screenshots show the fictional Polaris Observatory project and a sample conversation.*

## Installation

Use **Hermes Desktop 0.23 or later**. Vetvovod follows the language selected in Hermes Desktop.

1. Open **Capabilities → Plugins → Install from Git**.
2. Paste `https://github.com/Kabankok/hermes-vetvovod` and select the Hermes profile that should use the backend.
3. Confirm the installation and open **Vetvovod** from the sidebar.

<details>
<summary>Manual installation</summary>

Download the repository using **Code → Download ZIP** and locate your installation's `HERMES_HOME` directory.

1. Copy [`desktop/plugin.js`](desktop/plugin.js) to `$HERMES_HOME/desktop-plugins/branchwork/plugin.js`.
2. Open **Capabilities → Plugins** in Hermes Desktop and enable **Vetvovod** if needed.
3. For project file previews and excerpts from linked chats, install the backend in `plugins/branchwork` under the profile's home. Copy `plugin.yaml`, `__init__.py`, `project_context.py` and `dashboard/` into that directory. Run `hermes plugins enable branchwork` in that profile. If Hermes asks to restart the gateway, let active jobs finish first.

</details>

## Quick start

1. Open **Vetvovod → Map library → New map**.
2. Add a branch with **+** on either side of the main card, or start with a request in the map chat.
3. Select a branch and choose **Develop with Hermes** or **Find gaps**. Use **Discuss only** to talk through an idea and **Edit map** to let Hermes make changes. Proposed deletions require confirmation.

Try this prompt in **Edit map** mode.

> Build a mind map for a public observing night. Put preparation and the team on the left. Put observations and the field log on the right. Link the steps that need to happen in order.

[![English map chat with the Observations branch selected](docs/assets/board-chat.en.png)](docs/assets/board-chat.en.png)

## Working with maps

### Build and organize

- Use **Layout** to switch between **Both sides**, **To the right** and **Free placement**. Use the collapse control beside a branch to show or hide its children.
- Click a card to select it, double-click to rename it, or right-click for more actions. Open **Card settings** to edit the title, contents, type, outline, sources and connections. Use **Style** to select a fill and an icon. Adjust **Contrast** to soften or brighten both together.
- Pick a color under **Sticky notes** and place a note on a card or an empty spot. Use the handle to move it and the corner to resize it.
- Under **Image**, upload an image or generate a square cover using the image provider configured in Hermes. Click the cover on the card to enlarge it.

### Connect the map to your work

- Switch the project in Hermes to work with its own maps. Use the project menu in the map header to move a map to a different project. Use **Link chat** in the header to attach a conversation from that project. The map chat can use excerpts from that conversation when the backend is enabled.
- In **Card settings**, attach a project file or web link, or add a connection to another card. Click a labeled connection on the map to edit its label or description.
- Mark a card as a plan step and open **Work plan**. Use **Follow the plan** to see completed, ready and blocked steps. Ask Hermes to work through the next step from the route panel.
- Use **Map library** to find maps by title, project or linked chat.
- Use **Map library → Open map file** to open a `.branchwork.json` file as a new map in this project.
- In the same Hermes profile, use **Map library → From earlier boards → Copy and open** to copy a mind map from Whiteboard. The original board stays available.
- Use the trash icon beside a saved map to delete it. The confirmation shows the map name and explains that its map-chat history goes with it.

## Data and privacy

- Maps, map-chat history, drafts and images are stored locally by Hermes Desktop.
- The map chat uses a Hermes session with tools disabled. The selected model receives your message and map context. With the optional profile backend, that can include up to four text excerpts from project sources or the project's `AGENTS.md` and `README.md`, and up to six messages from the linked chat in the same project.
- Image generation uses the image provider configured in Hermes. A link or project file opens when you select it. You send drafts for a linked chat from that chat.
- The plugin uses Hermes project and chat stores in read-only mode. It has no telemetry, shell commands, background processes of its own or direct access to credential stores.

## Development

Point `HERMES_DESKTOP_SRC` at `apps/desktop/src` in a Hermes checkout and run the checks.

```text
node check.mjs
node --test tests/branchwork.test.mjs
python -m unittest discover -s tests -p test_project_context.py
```

## License

[MIT](LICENSE). Vetvovod is derived from [Adolanium/hermes-whiteboard](https://github.com/Adolanium/hermes-whiteboard).

## Vibe Seller Club

Vibe Seller Club is our online school for Ozon and Wildberries sellers. We teach sellers how to use AI tools to automate everyday work in their stores.

[School website](https://vladimir-kabanov.ru/) · [Vibe Seller Club on Telegram](https://t.me/vibe_coding_ozon_wb)
