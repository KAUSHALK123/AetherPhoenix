import type { PermissionRequest } from './permission';
import type { ArtifactItem } from './artifact';
import type { WorkflowState } from './workflow';

export type MessageRole = 'user' | 'planner' | 'system';

export type PlannerStatus =
  | 'idle'
  | 'processing'
  | 'planning'
  | 'clarifying'
  | 'ready'
  | 'waiting_for_approval'
  | 'permission_required'
  | 'executing'
  | 'completed'
  | 'error';

export interface TerminalOutputData {
  command: string;
  stdout: string;
  stderr?: string;
  status: 'COMPLETED' | 'FAILED';
}

export interface FileExplorerItem {
  name: string;
  size: string;
  type: 'folder' | 'file';
  dateModified: string;
}

export interface FileExplorerData {
  path: string;
  action: 'opened_folder' | 'opened_file' | 'created_folder' | 'revealed_artifact' | 'list_files';
  status: 'COMPLETED' | 'FAILED';
  items?: FileExplorerItem[];
}

export interface DesktopAppData {
  appName: string;
  executablePath?: string;
  pid?: number;
  status: 'LAUNCHED' | 'ACTIVE' | 'CLOSED';
}

export interface WebResearchData {
  query: string;
  sourcesCount: number;
  summary: string;
  topResults: { title: string; url: string; snippet: string }[];
}

export interface BrowserAutomationData {
  url: string;
  siteName?: string;
  query?: string;
  action: 'opened_url' | 'searched' | 'navigated' | 'interacted' | 'clicked submit' | 'auth_required' | 'input_required';
  status: 'COMPLETED' | 'RUNNING' | 'FAILED' | 'AUTH_REQUIRED' | 'INPUT_REQUIRED';
}

export interface HumanHandoffData {
  reason: string;
  url?: string;
  screenshot?: string;
  workflowId?: string;
  taskId?: string;
  status: 'WAITING_FOR_HUMAN' | 'RESUMED' | 'TIMED_OUT';
}

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  status?: PlannerStatus;
  timestamp: string;
  planData?: PlannerPlan;
  options?: string[];
  permissionData?: PermissionRequest;
  artifactData?: ArtifactItem;
  workflowData?: Partial<WorkflowState>;
  terminalOutputData?: TerminalOutputData;
  fileExplorerData?: FileExplorerData;
  desktopAppData?: DesktopAppData;
  webResearchData?: WebResearchData;
  browserData?: BrowserAutomationData;
  humanHandoffData?: HumanHandoffData;
}

export interface PlannerTask {
  task_id: string;
  task_name: string;
  description: string;
  category?: string;
  assigned_agent?: string;
  required_tool?: string;
  inputs?: Record<string, any>;
  input_parameters?: Record<string, any>;
  priority?: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
  risk_level?: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
  estimated_duration_seconds?: number;
  dependencies?: string[];
  expected_output?: string;
  status?: 'PENDING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'SKIPPED';
}

export interface PlannerMetadata {
  version?: string;
  generated_at?: string;
  planner_model?: string;
  execution_mode?: 'SAFE' | 'ASSISTED' | 'AUTONOMOUS';
  session_id?: string;
  workflow_id?: string;
  goal?: string;
}

export interface PlannerPlan {
  metadata?: PlannerMetadata;
  workflow_spec?: string;
  tasks?: PlannerTask[];
  dependency_graph?: Record<string, string[]>;
  estimated_time_seconds?: number;
  risks?: string[];
  required_permissions?: string[];
  expected_outputs?: string[];
  confidence_score?: number;
  execution_summary?: string;
  parallel_groups?: string[][];
}

export interface GeneratePlanRequest {
  goal: string;
  session_id?: string;
}

export interface PlannerResponse {
  session_id: string;
  status: 'ready' | 'clarifying' | 'error' | 'chat' | string;
  reply: string;
  action?: string;
  options?: string[];
}
