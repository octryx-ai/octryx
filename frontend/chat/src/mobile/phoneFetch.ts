import type { Fetcher } from "../features/plugins/pluginUiApi";
import { api } from "./mobileSession";

export const phoneFetch: Fetcher = (path, init) => api(path, init);
