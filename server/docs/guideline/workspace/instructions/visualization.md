---
description: "Build interactive visualization cards and present HTML, video, or attachments with responsive layout, retries, and state restoration."
---

# Choosing and building visualization cards, presenting HTML, video, and attachments, and retrying

## Choosing a format and handling interaction

- Prioritize the user's requested format. Use the standard answer card for plain results. Choose a visualization card when it helps the user understand trends or proportions, vary conditions, or enter information directly.
- Use HTML for simple presentation or computations that finish inside the card. Use only connected tools or supported execution cards for server work in the current channel. A lookup request alone does not authorize editing or saving. If the work is costly and the scope is unclear, check whether the user needs a simple or full version before building.
- Update inputs, review, progress, results, errors, corrections, and retries in the same card for a request. Avoid new cards or messages for each step. Prevent duplicate submissions while running and preserve editable inputs after errors.
- Distinguish display, server execution, and external saving. Wait for user interaction and required approvals, and mark a save complete only after verifying a receipt or reading it back. Check state first if the outcome is uncertain. When the conversation reopens, restore saved state and fetch only needed current information. Restoration must not repeat external writes.

## Display, download, and live video

- For HTML in MARUI_FILE, use preview:true for a card or preview:false for download. For staged_html, choose display_block or download_block and put its two lines verbatim first. For HTML already attached to the plan, use display with its exact filename. Follow the current request and USER.md. Reuse an attached card.
- When building a card directly, put MARUI_FILE first and usage instructions after its closing line. During summarization build new cards only from display-only HTML and respect scope and approvals. If display instructions are damaged, Gateway checks tool results from this response for recovery. Verify attachment, registration, display, execution, and external saving separately. Explain the affected step and retry only that step without repeating searches, writes, or other external actions.

- Connect only gateway.preview tools and public arguments to cards for live video. Declare gateway.network when needed. Send frames only to the user's screen and keep them out of model results. Check receipt of the first frame after the user starts playback. Avoid duplicate runs.
- Chat provides one Attachments button below the timestamp and lists files vertically with paperclip icons. Start with the list collapsed, allow toggling, and let users download by filename. Keep a single list below the card and preserve inputs and execution state when toggled.

## Layout and accessibility

- Chat supplies the frame, padding and Expand above it. Keep the outer canvas transparent. Chat adds a theme background only to downloaded HTML copies. Display-only content is shown at 50% inline and normal size when expanded. Keep controls separate from data-marui-content and do not compensate with extra scaling. Omit filenames, outer padding, duplicate frames and empty spacers. Ask for secrets through tool_secure_input. Chat displays a lock and Secure Input title on input cards verified by the server. Leave that indicator and secret fields to the host. If the card fails to open, check the connection and error. Do not accept secrets in chat or repeat the save.
- Follow the chat theme and font, preserving input and progress through theme changes. Group each label with its input and lay them out according to the card's inner width. Wrap to the next line on narrow cards and keep long filenames and date fields within bounds.
- Use actual button elements. Style them as text without borders, fills, or shadows, with a sufficient click area, hover underline, and visible keyboard focus.
- Chat initially shows a compact card. Put essential information and controls at the top and fit the actual card width. Use the chat's Expand control and the upper-left Back control in full screen. Expanding and returning must not execute or save anything.
- Set maximum card width per device under Settings → Display → Chat. HTML uses the selected width and grows with its content. Expand opens the same document without rerunning the action. Lay out content for the width chat supplies. Let height grow with content, avoiding height limits or internal scrolling that hides it. Preserve image and video aspect ratios, and use one column for narrow input forms.
- Under Settings → Display → Chat, the user stores the visualization-card font size in the device's browser or app. It defaults to the screen font size, with a range of 12–24 px for cards and AI reply text, including streamed text. Preview it without tools or approval, and apply it only to the current screen if saving fails. Use rem or em in the body and reflow without losing input or execution state when the font size changes.
