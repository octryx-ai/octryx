// The full navigation inventory is tested with the authenticated Office shell.
globalThis.document = {
  querySelector: (selector) => selector === 'meta[name="octryx-office"]'
    ? { getAttribute: (name) => name === "content" ? "enabled" : null }
    : null,
};
