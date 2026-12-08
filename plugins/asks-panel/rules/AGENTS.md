# Asks Side Panel Contract

When proposing concrete follow-up approvals or actions to the user:
- Format each ask line as: `**🟣 Say "<phrase>"** → <short context>` (or `**🟣 Say "<phrase>" → <target session>**` when it must be typed in a different session).
- Call `asks_push` with the reply text (or structured `asks` array) so the **Asks** side panel updates with one-click buttons. Use `newTurn: false` when adding asks from a follow-up step within the same turn so prior asks from that turn are not wiped.
- Never repeat an ask phrase after the user says `drop <phrase>`.
