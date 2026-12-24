/**
 * The API's lists, less what the screen does not offer. When the server stops listing one of these
 * values its line stops type-checking: delete it here.
 */
import type { AnalysisStep, JobKind, ModelInfo } from './api/models';

type Without<All, Gone extends All> = Exclude<All, Gone>;

export type OfferedStep = Without<AnalysisStep, 'synthetic'>;
export type OfferedKind = Without<JobKind, 'synthetic'>;
export type OfferedTask = Without<ModelInfo['task'], 'antispoof'>;
