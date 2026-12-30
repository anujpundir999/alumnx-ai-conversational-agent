export interface User {
  id: string;
  email: string;
  name: string;
  created_at: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface ConversationSummary {
  id: string;
  title: string;
  last_message_preview: string;
  message_count: number;
  total_tokens: number;
  total_cost_usd: number;
  total_cost_inr: number;
  created_at: string;
  updated_at: string;
}

export interface StageTelemetry {
  stage: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
  cost_inr: number;
  latency_ms: number;
}

export interface TelemetrySummary {
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
  cost_inr: number;
  latency_ms: number;
  stages: StageTelemetry[];
}

export interface CitationItem {
  chunk_id: string;
  section: string;
  pages: string;
  relevance_score: number;
  snippet: string;
}

export interface JobRecommendation {
  title: string;
  company: string;
  location: string;
  work_mode?: string;
  match_score: number;
  why_it_matches: string[];
  missing_skills: string[];
  recommended_alumnx_program?: string | null;
  apply_link: string;
}

export interface ResumeAttachmentMeta {
  filename: string;
  file_type: string;
  pages: number;
  pii_redacted: {
    emails: number;
    phones: number;
    addresses: number;
  };
}

export interface ResumeProfileMeta {
  skills: string[];
  years_of_experience: number;
  target_roles: string[];
  education: string[];
  projects: string[];
  summary: string;
}

export interface MessageMetadata {
  intent?: string;
  citations?: CitationItem[];
  job_recommendations?: JobRecommendation[];
  resume_profile?: ResumeProfileMeta | null;
  pii_redacted?: { emails: number; phones: number; addresses: number };
  attachment?: ResumeAttachmentMeta;
  refused?: boolean;
  warnings?: string[];
}

export type SentimentType = "HAPPY" | "NEUTRAL" | "NOT_HAPPY";

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  metadata_json: MessageMetadata;
  human_sentiment?: SentimentType | null;
  ai_sentiment?: SentimentType | null;
  category?: string | null;
  telemetry?: TelemetrySummary | null;
  created_at: string;
}

export interface ConversationMessagesResponse {
  conversation: ConversationSummary;
  messages: ChatMessage[];
}

export interface ChatResponse {
  conversation_id: string;
  conversation_title: string;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
  warnings: string[];
}

export interface SentimentCounts {
  HAPPY: number;
  NEUTRAL: number;
  NOT_HAPPY: number;
}

export interface CategoryCount {
  category: string;
  count: number;
}

export interface StageCostItem {
  stage: string;
  calls: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  cost_usd: number;
  cost_inr: number;
  avg_latency_ms: number;
}

export interface AnalyticsSummary {
  total_conversations: number;
  total_messages: number;
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_cost_usd: number;
  total_cost_inr: number;
  usd_to_inr_rate: number;
  avg_latency_ms: number;
  silent_dissatisfaction_count: number;
  question_categories: CategoryCount[];
  human_sentiment: SentimentCounts;
  ai_sentiment: SentimentCounts;
  stage_breakdown: StageCostItem[];
}

export interface AnalyticsConversationRow {
  id: string;
  title: string;
  user_email: string;
  user_name: string;
  message_count: number;
  total_tokens: number;
  total_cost_usd: number;
  total_cost_inr: number;
  avg_latency_ms: number;
  primary_category?: string | null;
  human_sentiment?: SentimentType | null;
  ai_sentiment?: SentimentType | null;
  silent_dissatisfaction: boolean;
  updated_at: string;
}

export interface AnalyticsConversationsResponse {
  items: AnalyticsConversationRow[];
  total: number;
  page: number;
  page_size: number;
}
