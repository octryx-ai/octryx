# Foundry UI source package

This private source distribution targets TypeScript bundlers and React 18. The host provides React.
Import only the component you use. Keep Python SDKs independent of the browser.

## Adopt or update

Use the complete directory as a versioned unit. The authoring copy is in the Octryx web source.
Consumer checkouts carry their own snapshot so builds work without a registry or another checkout.
Do not edit a downstream copy independently. Bump the package version before distributing changes.
Compare a candidate and an installed copy with `git diff --no-index -- <candidate> <installed>`.
Replace the snapshot only after reviewing the diff. Run both hosts' type, build and UI checks.
This package does not download or auto-install updates.

## Host responsibilities

- Load palette.css before mapping light and dark --fdy-* tokens to the active --cs-* theme.
  Include --cs-line and --cs-on-accent. Import standard-list.css and standard-form.css where needed.
- Use TableFrame for an existing table with custom rows. For new lists supply a ListSpec with stable keys,
  named columns, trusted cell render functions and optional search text. Never evaluate server-provided code.
- StandardForm accepts text, select and checkbox fields. Keep values and server errors in the host.
  Return the save promise. Reset drafts deliberately when the owning object changes.
  Keep secrets and irreversible operations in dedicated, server-authorized flows.
- Use createSlot for strict validation in tests. Use createHostSlot to isolate invalid entries at runtime.
  Mount SlotOutlet with the actual object's workspace and server-provided capabilities.
  Keys reset view state across workspaces. The host must key changes of the underlying object.
  Scope filtering is presentation only. Authorize every read and write on the server.
- Trusted components run in the host process. A render boundary is not a security boundary.
  Keep third-party bundles in an isolated frame and restrict their host methods.
