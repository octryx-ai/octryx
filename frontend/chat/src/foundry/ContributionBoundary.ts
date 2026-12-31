import { Component, Suspense, createElement } from "react";
import type { ReactNode } from "react";

type Props = { id: string; children?: ReactNode };
type State = { failed: boolean };

// Contains one contribution. The notice names the view but never shows the error itself.
export class ContributionBoundary extends Component<Props, State> {
  state: State = { failed: false };

  static getDerivedStateFromError(): State {
    return { failed: true };
  }

  render(): ReactNode {
    const { id, children } = this.props;
    if (this.state.failed) {
      return createElement(
        "div",
        { role: "alert" },
        createElement("span", null, `Extension view failed: ${id}. `),
        createElement("button", { type: "button", onClick: () => this.setState({ failed: false }) }, "Retry"),
      );
    }
    return createElement(
      Suspense,
      { fallback: createElement("div", { role: "status" }, "Loading extension view…") },
      children,
    );
  }
}
