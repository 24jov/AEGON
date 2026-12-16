export const isMac =
  typeof navigator !== "undefined" && /Mac|iPhone|iPad|iPod/.test(navigator.platform);

export const modSymbol = isMac ? "⌘" : "Ctrl";

export const modEnter = `${modSymbol} ↵`;
