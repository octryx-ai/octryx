// What other clients may use of the companion: what needs the person, handovers and the session pool.
export { sendAttentionAction } from "./companionApi";
export { needsYou } from "./companionGroups";
export { acceptedSessionId, isHandoverAccept } from "./companionHandoverModel";
export {
  needsText, orderPool, POOL_EMPTY, POOL_PATH, readPool, refusalWords, runNowText, takePath, type PoolEntry,
} from "./companionPoolModel";
export { readAttention } from "./companionRead";
