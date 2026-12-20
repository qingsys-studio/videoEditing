/**
 * 前端统一 REST API 客户端入口（收敛于 services/ 层）。
 */

export {
  getApiBase,
  isDesktopWebView,
  postNativeMessage,
  resolveApiUrl,
  studioApi,
} from "../api/studio";

export type {
  ActionProposalItem,
  BlueprintBeat,
  BlueprintShot,
  DecisionMenuItem,
  DecisionMenuOption,
  DirectorChatMessage,
  EditBlueprint,
  FinalArtifactInfo,
  FxStyleItem,
  HealthInfo,
  MediaAssetItem,
  NarrativeStyleFileItem,
  NarrativeStyleItem,
  PipelineStageSummary,
  PipelineStateSummary,
  SkillsPayload,
  StudioSettingsPayload,
  WorkspaceContextDoc,
  WorkspaceSnapshot,
} from "../api/studio";
