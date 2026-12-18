export type UserRoleName = 'ADMIN' | 'INVESTIGATOR' | 'ANALYST' | 'VIEWER'

export interface UserBrief {
  id: number
  username: string
  full_name: string
  email: string
  role_name: string
  department: string
}

export interface UserOut {
  id: number
  username: string
  email: string
  full_name: string
  department: string
  role_id: number
  role_name: UserRoleName
  is_active: boolean
  is_synthetic: boolean
  last_login_at: string | null
  created_at: string
}

export interface RoleOut {
  id: number
  name: string
  description: string
  permissions_json: Record<string, boolean>
}

export interface InvestigationListItem {
  id: number
  investigation_code: string
  title: string
  description: string
  category: string
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  status: 'New' | 'Active' | 'Under Review' | 'Pending Verification' | 'Escalated' | 'Closed'
  progress_percent: number
  lead_investigator: UserBrief | null
  evidence_count: number
  osint_finding_count: number
  is_synthetic: boolean
  created_at: string
  updated_at: string
}

export interface AssignmentOut {
  id: number
  investigation_id: number
  user: UserBrief
  assignment_role: string
  assigned_by_name: string | null
  assigned_at: string
}

export interface InvestigationNoteOut {
  id: number
  investigation_id: number
  note_type: string
  content: string
  is_verified_fact: boolean
  author: UserBrief
  created_at: string
  updated_at: string
}

export interface InvestigationDetailOut {
  id: number
  investigation_code: string
  title: string
  description: string
  category: string
  priority: 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
  status: 'New' | 'Active' | 'Under Review' | 'Pending Verification' | 'Escalated' | 'Closed'
  progress_percent: number
  summary: string
  conclusion: string
  is_synthetic: boolean
  created_by: UserBrief
  lead_investigator: UserBrief | null
  assignments: AssignmentOut[]
  notes: InvestigationNoteOut[]
  evidence_count: number
  osint_task_count: number
  osint_finding_count: number
  report_count: number
  created_at: string
  updated_at: string
  closed_at: string | null
}

export interface TimelineEventOut {
  timestamp: string
  domain: string
  event_type: string
  title: string
  description: string
  actor_name: string
  reference_code: string | null
  epistemic_label: string | null
}

export interface EvidenceOut {
  id: number
  evidence_code: string
  investigation_id: number
  investigation_code: string
  investigation_title: string
  category: string
  description: string
  source_info: string
  collection_date: string
  upload_timestamp: string
  original_filename: string
  mime_type: string
  file_extension: string
  file_size_bytes: number
  sha256_hash: string
  file_metadata_json: Record<string, unknown>
  submitted_by: UserBrief
  current_custodian: UserBrief
  examination_status: string
  integrity_status: string
  last_verified_at: string | null
  remarks: string
  is_synthetic: boolean
  created_at: string
}

export interface EvidenceHashOut {
  id: number
  algorithm: string
  hash_value: string
  verification_status: string
  checked_by_name: string | null
  checked_at: string
  notes: string
}

export interface CustodyEventOut {
  id: number
  event_code: string
  evidence_id: number
  evidence_code: string
  investigation_id: number
  investigation_code: string
  event_type: string
  actor_name: string
  actor_username: string
  from_user_name: string | null
  to_user_name: string | null
  sha256_snapshot: string
  integrity_status: string
  notes: string
  ip_address: string | null
  created_at: string
}

export interface EvidenceDetailOut extends EvidenceOut {
  hash_history: EvidenceHashOut[]
  custody_events: CustodyEventOut[]
}

export interface IntegrityVerifyResponse {
  evidence_id: number
  evidence_code: string
  expected_sha256: string
  actual_sha256: string | null
  verification_status: string
  integrity_status: string
  checked_at: string
  notes: string
}

export interface ForensicFindingOut {
  id: number
  finding_code: string
  examination_id: number
  evidence_id: number
  investigation_id: number
  title: string
  category: string
  severity: string
  origin_kind: 'AUTOMATED_EXTRACTION' | 'INVESTIGATOR_OBSERVATION'
  verification_status: string
  description: string
  details_json: Record<string, unknown>
  created_by_name: string
  created_at: string
  updated_at: string
}

export interface ForensicExaminationOut {
  id: number
  exam_code: string
  evidence_id: number
  evidence_code: string
  original_filename: string
  investigation_id: number
  investigation_code: string
  examiner: UserBrief
  status: string
  integrity_verified: boolean
  extracted_metadata: Record<string, unknown>
  automated_indicators: Record<string, unknown>
  examiner_observations: string
  methodology: string
  summary: string
  findings: ForensicFindingOut[]
  started_at: string
  completed_at: string | null
  updated_at: string
}

export interface ForensicDashboardOut {
  total_evidence: number
  pending_examinations: number
  verified_integrity_count: number
  mismatch_or_missing_count: number
  active_investigation_evidence_count: number
  by_category: Array<{ name: string; count: number }>
  by_examination_status: Array<{ name: string; count: number }>
  recent_custody_events: CustodyEventOut[]
}

export interface OSINTSourceOut {
  id: number
  source_key: string
  name: string
  source_type: string
  description: string
  base_url: string
  requires_api_key: boolean
  is_configured: boolean
  is_enabled: boolean
  is_live_provider: boolean
}

export interface OSINTTaskOut {
  id: number
  task_code: string
  investigation_id: number
  investigation_code: string
  query: string
  selected_sources: string[]
  status: string
  execution_mode: string
  result_count: number
  notes: string
  created_by_name: string
  created_at: string
  completed_at: string | null
}

export interface LinkedEvidenceBrief {
  link_id: number
  evidence_id: number
  evidence_code: string
  original_filename: string
  link_rationale: string
}

export interface OSINTFindingOut {
  id: number
  finding_code: string
  investigation_id: number
  investigation_code: string
  task_id: number | null
  source_name: string
  source_url: string
  query_used: string
  origin_type: 'DEMONSTRATION' | 'MANUAL_ENTRY' | 'LIVE_PUBLIC_API'
  is_synthetic: boolean
  title: string
  retrieved_info: string
  category: string
  collection_timestamp: string
  publication_timestamp: string | null
  relevance_status: 'Unreviewed' | 'Relevant' | 'Irrelevant'
  verification_status: 'Unverified' | 'Pending Verification' | 'Verified' | 'Disputed'
  relevance_notes: string
  investigator_remarks: string
  created_by_name: string
  reviewed_by_name: string | null
  linked_evidence: LinkedEvidenceBrief[]
  created_at: string
  updated_at: string
}

export interface OSINTDashboardOut {
  total_tasks: number
  total_findings: number
  pending_verification: number
  verified_findings: number
  relevant_findings: number
  findings_by_source: Array<{ name: string; count: number }>
  findings_by_origin: Array<{ name: string; count: number }>
  recent_tasks: OSINTTaskOut[]
}

export interface ReportOut {
  id: number
  report_code: string
  investigation_id: number
  investigation_code: string
  investigation_title: string
  title: string
  format: 'PDF' | 'CSV'
  sha256_hash: string
  include_unverified: boolean
  summary_snapshot: Record<string, unknown>
  generated_by_name: string
  generated_at: string
}

export interface DashboardOverviewOut {
  total_investigations: number
  active_investigations: number
  escalated_investigations: number
  closed_investigations: number
  total_evidence: number
  verified_integrity_count: number
  integrity_rate_percent: number
  pending_forensic_exams: number
  total_osint_tasks: number
  total_osint_findings: number
  osint_pending_verification: number
  total_reports: number
  investigations_by_status: Array<{ name: string; count: number }>
  investigations_by_priority: Array<{ name: string; count: number }>
  evidence_by_category: Array<{ name: string; count: number }>
  osint_by_verification: Array<{ name: string; count: number }>
  recent_investigations: InvestigationListItem[]
  recent_activity: Array<{
    id: number
    action: string
    actor: string
    resource_type: string
    resource_id: string | null
    status: string
    created_at: string
  }>
}

export interface GlobalSearchHit {
  entity_type: string
  id: number
  code: string
  title: string
  subtitle: string
  link_path: string
  timestamp: string
}

export interface NotificationOut {
  id: number
  title: string
  message: string
  severity: string
  link_path: string | null
  is_read: boolean
  created_at: string
}

export interface SystemSettingOut {
  id: number
  setting_key: string
  setting_value: string
  value_type: string
  description: string
  is_sensitive: boolean
  updated_at: string
}

export interface AuditLogOut {
  id: number
  actor_id: number | null
  actor_username: string
  actor_role: string
  action: string
  resource_type: string
  resource_id: string | null
  investigation_id: number | null
  status: string
  details_json: Record<string, unknown>
  ip_address: string | null
  created_at: string
}

export interface UnifiedWorkspaceOut {
  investigation: InvestigationDetailOut
  evidence: EvidenceOut[]
  forensic_examinations: ForensicExaminationOut[]
  forensic_findings: ForensicFindingOut[]
  osint_tasks: OSINTTaskOut[]
  osint_findings: OSINTFindingOut[]
  reports: ReportOut[]
  custody_events: CustodyEventOut[]
  timeline: TimelineEventOut[]
}

export interface EntityOccurrenceOut {
  id: number
  source_record_type: string
  source_record_id: number
  source_record_code: string
  source_location: string
  snippet: string
}

export interface ExtractedEntityOut {
  id: number
  entity_code: string
  investigation_id: number
  entity_type: string
  original_value: string
  normalised_value: string
  is_uncertain_date: boolean
  extraction_method: string
  confidence_note: string
  occurrences: EntityOccurrenceOut[]
  created_at: string
}

export interface RelationshipSignalOut {
  id: number
  signal_type: string
  signal_name: string
  signal_score: number
  evidence_detail: string
  source_reference: string
}

export interface RelationshipReviewOut {
  id: number
  reviewer_id: number
  reviewer_name: string
  previous_status: string
  decision: string
  remarks: string
  contradiction_reviewed: boolean
  created_at: string
}

export interface CandidateRelationshipOut {
  id: number
  relationship_code: string
  investigation_id: number
  source_type: string
  source_id: number
  source_code: string
  source_label: string
  target_type: string
  target_id: number
  target_code: string
  target_label: string
  relationship_type: string
  similarity_score: number
  scoring_methodology: string
  explanation: string
  supporting_info: string[]
  contradictory_info: string[]
  has_contradiction: boolean
  review_status: string
  signals: RelationshipSignalOut[]
  reviews: RelationshipReviewOut[]
  created_at: string
  updated_at: string
}

export interface GraphNodeOut {
  id: string
  node_type: string
  code: string
  label: string
  status: string
  link_path: string
  degree?: number
  centrality?: number
}

export interface GraphEdgeOut {
  id: string
  relationship_id?: number
  relationship_code?: string
  source: string
  target: string
  edge_type: string
  label: string
  review_status: string
  has_contradiction?: boolean
  score: number
}

export interface RelationshipGraphOut {
  investigation_id: number
  investigation_code: string
  stats: {
    node_count: number
    edge_count: number
    candidate_relationship_count: number
    entity_count: number
  }
  nodes: GraphNodeOut[]
  edges: GraphEdgeOut[]
}

export interface IntelligenceTimelineEventOut {
  timestamp: string
  category: string
  date_kind: string
  title: string
  description: string
  source_code: string
  link_path: string
  is_uncertain_date: boolean
  has_contradiction: boolean
}

export interface EvaluationMetricOut {
  id: number
  domain: string
  metric_name: string
  metric_value: number
  unit: string
  details_json: Record<string, unknown>
}

export interface EvaluationRunOut {
  id: number
  run_code: string
  dataset_name: string
  description: string
  total_duration_ms: number
  created_at: string
  metrics: EvaluationMetricOut[]
}
