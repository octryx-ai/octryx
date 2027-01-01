import { NamedServiceNowAuthFields } from "../../components/namedConnections/NamedServiceNowAuthFields";
import type { SignInFieldsProps } from "../types";

export function SignInFields({ connector: _connector, ...props }: SignInFieldsProps) {
  return <NamedServiceNowAuthFields {...props} />;
}
