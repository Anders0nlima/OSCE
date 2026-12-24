import type { User, UserRole } from "./auth";

export interface UserCreatePayload {
  name: string;
  email: string;
  registration_number?: string | null;
  role: UserRole;
  is_active?: boolean;
}

export interface UserUpdatePayload {
  name?: string;
  registration_number?: string | null;
  role?: UserRole;
  is_active?: boolean;
}

export interface UserListResponse {
  items: User[];
  total: number;
}

export interface ImportIssue {
  row_number: number;
  name: string;
  email: string;
  registration_number: string;
  severity: "error" | "warning";
  message: string;
}

export interface UserImportResult {
  dry_run: boolean;
  total_rows: number;
  valid_rows: number;
  created_count: number;
  reused_count: number;
  updated_count: number;
  enrolled_count: number;
  error_count: number;
  warning_count: number;
  issues: ImportIssue[];
  users: User[];
}

export type ExamStatus = "DRAFT" | "OPEN" | "CLOSED" | "PUBLISHED";
export type ExamShift = "MANHA" | "TARDE" | "UNICO";
export type GradingRule =
  | "SIMPLE_AVERAGE"
  | "WEIGHTED_AVERAGE"
  | "SUM"
  | "PROPORTIONAL_SCALE";
export type StaffRole = "COORDINATOR" | "EDITOR" | "EVALUATOR";
export type StudentExamStatus = "ENROLLED" | "ABSENT";

export interface ExamCreatePayload {
  title: string;
  academic_term: string;
  discipline: string;
  semester?: string | null;
  exam_date?: string | null;
  shift: ExamShift;
  station_duration_minutes: number;
  grading_rule: GradingRule;
  target_scale: number;
  floor_at_zero: boolean;
}

export type ExamUpdatePayload = Partial<ExamCreatePayload>;

export interface ExamStaffPayload {
  user_id: number;
  staff_role: StaffRole;
  assigned_station_number?: number | null;
}

export interface ExamStaffPublic {
  id: number;
  exam_id: number;
  user_id: number;
  staff_role: StaffRole;
  assigned_station_number: number | null;
  created_at: string;
  user: User;
}

export interface ExamStudentPublic {
  id: number;
  exam_id: number;
  user_id: number;
  status: StudentExamStatus;
  created_at: string;
  user: User;
}

export interface ExamSummary {
  id: number;
  title: string;
  academic_term: string;
  discipline: string;
  semester: string | null;
  exam_date: string | null;
  shift: ExamShift;
  station_duration_minutes: number;
  grading_rule: GradingRule;
  target_scale: number;
  floor_at_zero: boolean;
  status: ExamStatus;
  created_by_id: number;
  created_at: string;
  updated_at: string;
  staff_count: number;
  students_count: number;
  stations_count: number;
}

export interface ExamDetail extends ExamSummary {
  staff_members: ExamStaffPublic[];
  enrolled_students: ExamStudentPublic[];
}

export type ChecklistItemType = "BINARY" | "GRADED";

export interface ChecklistOption {
  id: string;
  label: string;
  points: number;
}

export interface ChecklistItemInput {
  prompt: string;
  description?: string | null;
  item_type: ChecklistItemType;
  options: ChecklistOption[];
  evaluated_by_actor: boolean;
  eliminatory_option_id?: string | null;
}

export interface ChecklistBlockInput {
  title: string;
  max_score?: number | null;
  items: ChecklistItemInput[];
}

export interface ChecklistItem extends ChecklistItemInput {
  id: number;
  block_id: number;
  order_index: number;
  is_annulled: boolean;
}

export interface ChecklistBlock {
  id: number;
  station_id: number;
  order_index: number;
  title: string;
  max_score: number | null;
  computed_max_score: number;
  items: ChecklistItem[];
}

export interface StationAttachment {
  id: number;
  station_id: number;
  label: string | null;
  filename: string;
  content_type: string;
  file_size: number;
  created_at: string;
}

export interface Station {
  id: number;
  exam_id: number;
  station_number: number;
  title: string;
  major_area: string | null;
  system_name: string | null;
  competency: string | null;
  scenario: string | null;
  clinical_case: string | null;
  use_door_command: boolean;
  door_command: string | null;
  use_desk_command: boolean;
  desk_command: string | null;
  use_examiner_notes: boolean;
  examiner_notes: string | null;
  use_actor_script: boolean;
  actor_script: string | null;
  use_materials: boolean;
  materials_list: string | null;
  weight: number;
  max_score: number;
  created_at: string;
  updated_at: string;
  attachments: StationAttachment[];
  checklist_blocks: ChecklistBlock[];
}

export interface StationCreatePayload {
  station_number?: number | null;
  title: string;
  major_area?: string | null;
  system_name?: string | null;
  competency?: string | null;
  scenario?: string | null;
  clinical_case?: string | null;
  use_door_command?: boolean;
  door_command?: string | null;
  use_desk_command?: boolean;
  desk_command?: string | null;
  use_examiner_notes?: boolean;
  examiner_notes?: string | null;
  use_actor_script?: boolean;
  actor_script?: string | null;
  use_materials?: boolean;
  materials_list?: string | null;
  weight?: number;
}

export type StationUpdatePayload = Partial<StationCreatePayload>;

export interface ReadinessIssue {
  step: "basic" | "staff" | "students" | "stations";
  message: string;
}

export interface ExamReadiness {
  exam_id: number;
  is_ready: boolean;
  stations_count: number;
  students_count: number;
  staff_count: number;
  issues: ReadinessIssue[];
}

export interface EvaluatorStationBrief {
  id: number;
  station_number: number;
  title: string;
  scenario: string | null;
  clinical_case: string | null;
  max_score: number;
  is_assigned_to_me: boolean;
}

export interface EvaluatorExamBrief {
  id: number;
  title: string;
  academic_term: string;
  discipline: string;
  shift: ExamShift;
  station_duration_minutes: number;
  floor_at_zero: boolean;
  status: ExamStatus;
  assigned_station_number: number | null;
  stations: EvaluatorStationBrief[];
}

export interface BundleStudentItem {
  id: number;
  name: string;
  email: string;
  registration_number: string | null;
}

export interface BundleEvaluatedRecord {
  student_id: number;
  evaluator_id: number;
  evaluator_name: string;
  final_score: number;
  evaluated_at: string;
  client_uuid: string;
}

export interface StationOfflineBundle {
  exam: EvaluatorExamBrief;
  station: Station;
  students: BundleStudentItem[];
  already_evaluated: BundleEvaluatedRecord[];
}

export interface EvaluationSyncItemPayload {
  client_uuid: string;
  exam_id: number;
  station_id: number;
  student_id: number;
  answers: Record<string, string>;
  student_feedback?: string | null;
  internal_note?: string | null;
  evaluated_at: string;
}

export interface EvaluationSyncResultItem {
  client_uuid: string;
  status: "synced" | "already_synced" | "conflict" | "error";
  evaluation_id: number | null;
  final_score: number | null;
  eliminated: boolean | null;
  detail: string | null;
}

export interface EvaluationSyncBatchResponse {
  results: EvaluationSyncResultItem[];
}

export interface ConferenceStationInfo {
  id: number;
  station_number: number;
  title: string;
  max_score: number;
  weight: number;
  evaluated_count: number;
}

export interface ConferenceCell {
  station_id: number;
  evaluation_id: number | null;
  cell_status: "EVALUATED" | "PENDING" | "ABSENT";
  raw_score: number | null;
  final_score: number | null;
  eliminated: boolean;
  evaluator_name: string | null;
  evaluated_at: string | null;
  raw_answers: Record<string, string>;
  current_answers: Record<string, string>;
  student_feedback: string | null;
  internal_note: string | null;
}

export interface ConferenceStudentRow {
  student_id: number;
  name: string;
  email: string;
  registration_number: string | null;
  student_status: StudentExamStatus;
  cells: ConferenceCell[];
  total_score: number;
  final_grade: number;
}

export interface ConferenceSummary {
  total_students: number;
  absent_students: number;
  total_cells: number;
  evaluated_cells: number;
  pending_cells: number;
  average_final_grade: number;
}

export interface ExamConferenceResponse {
  exam_id: number;
  title: string;
  academic_term: string;
  discipline: string;
  shift: ExamShift;
  status: ExamStatus;
  grading_rule: GradingRule;
  target_scale: number;
  floor_at_zero: boolean;
  stations: ConferenceStationInfo[];
  rows: ConferenceStudentRow[];
  summary: ConferenceSummary;
}

export interface RevisionActionResponse {
  message: string;
  affected_evaluations: number;
}

export interface ImpactedEvaluationItem {
  evaluation_id: number;
  student_id: number;
  student_name: string;
  registration_number: string | null;
  raw_score: number;
  final_score: number;
  eliminated: boolean;
  raw_answers: Record<string, string>;
  current_answers: Record<string, string>;
  student_feedback: string | null;
  internal_note: string | null;
}

export interface AuditLogEntry {
  id: number;
  exam_id: number;
  station_id: number | null;
  evaluation_id: number | null;
  actor_user_id: number;
  actor_name: string;
  actor_email: string;
  action: string;
  target_label: string;
  justification: string;
  previous_value: Record<string, unknown>;
  new_value: Record<string, unknown>;
  affected_count: number;
  created_at: string;
}

export interface PublishExamResponse {
  exam_id: number;
  status: ExamStatus;
  notified_count: number;
  message: string;
}

export interface StudentExamSummary {
  exam_id: number;
  title: string;
  academic_term: string;
  discipline: string;
  semester: string | null;
  exam_date: string | null;
  shift: ExamShift;
  grading_rule: GradingRule;
  target_scale: number;
  student_status: StudentExamStatus;
  stations_count: number;
  total_score: number;
  final_grade: number;
}

export interface StudentMirrorItem {
  item_id: number;
  prompt: string;
  description: string | null;
  evaluated_by_actor: boolean;
  is_annulled: boolean;
  expected_label: string;
  expected_points: number;
  selected_option_id: string | null;
  selected_label: string;
  selected_points: number;
  options: ChecklistOption[];
}

export interface StudentMirrorBlock {
  block_id: number;
  title: string;
  max_score: number | null;
  items: StudentMirrorItem[];
}

export interface StudentStationBulletin {
  station_id: number;
  station_number: number;
  title: string;
  major_area: string | null;
  competency: string | null;
  clinical_case: string | null;
  max_score: number;
  evaluated: boolean;
  final_score: number;
  eliminated: boolean;
  evaluated_at: string | null;
  student_feedback: string | null;
  blocks: StudentMirrorBlock[];
}

export interface StudentExamBulletin extends StudentExamSummary {
  stations: StudentStationBulletin[];
}

export interface StationBankItem {
  station_id: number;
  exam_id: number;
  exam_title: string;
  academic_term: string;
  discipline: string;
  station_number: number;
  title: string;
  major_area: string | null;
  system_name: string | null;
  competency: string | null;
  scenario: string | null;
  clinical_case: string | null;
  max_score: number;
  blocks_count: number;
  items_count: number;
  attachments_count: number;
  created_at: string;
}

export interface StationBankResponse {
  items: StationBankItem[];
  major_areas: string[];
  systems: string[];
  scenarios: string[];
  disciplines: string[];
}

export interface AreaPerformanceMetric {
  label: string;
  stations_count: intOrNumber;
  evaluations_count: number;
  average_percentage: number;
}

type intOrNumber = number;

export interface DifficultItemMetric {
  station_id: number;
  station_title: string;
  discipline: string;
  academic_term: string;
  prompt: string;
  evaluations_count: number;
  average_percentage: number;
}

export interface InstitutionalExamItem {
  exam_id: number;
  title: string;
  academic_term: string;
  discipline: string;
  shift: string;
  status: string;
  stations_count: number;
  students_count: number;
  evaluated_students_count: number;
  average_final_grade: number;
}

export interface InstitutionalOverviewResponse {
  total_exams: number;
  published_exams: number;
  total_evaluations: number;
  average_final_grade: number;
  exams: InstitutionalExamItem[];
  by_major_area: AreaPerformanceMetric[];
  by_competency: AreaPerformanceMetric[];
  difficult_items: DifficultItemMetric[];
}
