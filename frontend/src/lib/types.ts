export type Skill = 'speaking' | 'writing' | 'listening' | 'reading'
export type Method = 'auto' | 'ai' | 'local'
export type IeltsType = 'academic' | 'general'

export interface User { id: number; username: string; display_name: string; theme: 'light' | 'dark' | 'system'; ielts_type: IeltsType }
export interface KeyState { configured: boolean; hint: string; unreadable?: boolean }
export interface AudioSettings { device_id: string; noise_suppression: boolean; echo_cancellation: boolean; auto_gain: boolean; bitrate: number; live_transcription: 'ask' | 'on' | 'off' }
export interface Settings {
  ielts_type: IeltsType
  target_overall: number; target_speaking: number; target_writing: number; target_listening: number; target_reading: number
  exam_date: string | null; daily_study_minutes: number; preferred_study_time: string | null
  daily_new_words: number; daily_review_words: number; srs_intervals: number[]; srs_mastered_days: number
  ai_provider: 'none' | 'anthropic' | 'openai'; ai_base_url: string; ai_model: string; ai_api_key: KeyState; ai_ready: boolean
  claude_models: string[]; default_claude_model: string
  transcription_provider: 'browser' | 'whisper' | 'openai' | 'manual'; transcription_base_url: string; transcription_model: string; transcription_api_key: KeyState
  pronunciation_model: string; pronunciation_ready: boolean; whisper_installed: boolean
  audio_settings: AudioSettings; theme: 'light' | 'dark' | 'system'; explanation_language: 'en' | 'az' | 'both'
}

export interface SpeakingQuestion {
  id: number; part: 1 | 2 | 3; topic: string; question: string; bullets: string[]; vocabulary: string[][]; parent_id: number | null; source: string
  best_band?: number | null; answered?: boolean
}
export interface Recording {
  id: number; answer_id: number | null; label: string; mime_type: string; size_bytes: number; duration_seconds: number
  audio_metrics: Partial<AudioMetrics>; transcript: string; transcript_source: string; status: 'partial' | 'saved'; created_at: string; question?: string
}
export interface AudioMetrics { pause_count: number; long_pause_count: number; longest_pause: number; mean_pause: number; silence_ratio: number; speaking_seconds: number }
export interface Correction { original: string; corrected: string; category: string; explanation: string }
export interface Criterion { band: number | null; reason: string; improve: string; evidence?: string[] }
export interface Alternative { phrase: string; alternatives: string[]; comment?: string }
export interface Repeated { word: string; count?: number; alternatives: string[]; in_question?: boolean }
export interface AssessmentDetails {
  method: 'local' | 'ai'; version: string; provider?: string; model?: string; confidence: string; overall: number | null; overall_note: string; notice?: string
  criteria: Record<string, Criterion>; errors: Correction[]; corrected_text: string; improved_version: string
  vocabulary: { levels?: Record<string, number>; advanced_words?: string[]; advanced_share?: number; variety?: number; repeated: Repeated[]; weak_phrases?: Alternative[] }
  recommendations: string[]; strengths: string[]; weaknesses: string[]; structure_advice: string[]; linking: Record<string, string[]>
  statistics: Record<string, any>; not_assessed: { criterion: string; reason: string }[]
  weak_arguments?: { text: string; comment: string }[]; unsupported_statements?: { text: string; comment: string }[]; register?: { text?: string; phrase?: string; comment: string }[]
  unnatural?: Alternative[]; suggested_vocabulary?: { phrase: string; meaning: string }[]; ai_repeated?: Alternative[]
  pronunciation_audio?: { band?: number | null; reason?: string; issues?: any[]; source?: string; model?: string; [k: string]: any }
}
export interface Assessment { id: number; method: 'local' | 'ai'; overall: number | null; created_at: string; details: AssessmentDetails; [criterion: string]: any }
export interface SpeakingAnswer {
  id: number; transcript: string; input_mode: 'typed' | 'recorded'; status: string; mock_id: number | null; created_at: string; updated_at: string; question: SpeakingQuestion
  words: number; recordings: Recording[]; overall: number | null; method: string | null; assessment: Assessment | null; assessment_count: number; statistics: Record<string, any> | null
}

export interface WritingQuestion { id: number; task: 1 | 2; ielts_type: string; category: string; title: string; prompt: string; visual: Visual | null; source: string; best_band?: number | null; answered?: boolean; draft?: boolean }
export interface WritingAnswer {
  id: number; word_count: number; time_spent_seconds: number; revision: number; status: 'draft' | 'submitted' | 'assessed'; submitted_at: string | null; mock_id: number | null
  created_at: string; updated_at: string; overall: number | null; method: string | null; text: string; excerpt?: string; question: WritingQuestion; assessment: Assessment | null; assessment_count: number
}
export type Visual = any

export interface QuestionGroup { key: string; type: string; instruction: string; options?: string[]; layout?: { title?: string; lines: string[] }; map?: any }
export interface Section { number: number; title: string; subtitle?: string; context?: string; seconds?: number; audio?: string; groups: QuestionGroup[]; paragraphs?: { label: string; heading?: string; text: string }[]; transcript?: string[][] }
export interface TestQuestion { id: number; number: number; section: number; group_key: string; type: string; prompt: string; options: string[]; answers?: string[]; explanation?: string; given?: string; is_correct?: boolean }
export interface Attempt {
  id: number; skill: 'listening' | 'reading'; section: number | null; mode: 'practice' | 'exam'; status: 'in_progress' | 'completed'; flags: number[]; playback: Record<string, any>
  started_at: string; deadline: string | null; completed_at: string | null; time_spent_seconds: number; raw_score: number | null; total: number | null; band: number | null; auto_submitted: boolean
  mock_id: number | null; draft: Record<string, string>; server_now: string; test: { id: number; title: string; ielts_type: string }; sections: Section[]; questions: TestQuestion[]
  by_type?: TypeStat[]; by_section?: { section: number; title: string; correct: number; total: number }[]
}
export interface TypeStat { type: string; answered: number; correct: number; accuracy: number }
export interface TestSummary {
  id: number; title: string; description: string; total_questions: number; source: string; ielts_type: string; best_band: number | null; attempts: number; in_progress: number | null
  sections: { number: number; title: string; questions: number; types: string[]; seconds: number | null; words: number | null; best_accuracy: number | null }[]
}
export interface Highlight { id: number; reading_test_id: number; section: number; paragraph: number; start: number; end: number; text: string; note: string; kind: 'highlight' | 'passage'; created_at: string; title?: string }

export interface Word {
  id: number; word: string; ipa: string; cefr: string; part_of_speech: string; definition: string; translation_az: string; synonyms: string[]; antonyms: string[]; collocations: string[]; examples: string[]
  topic: string; ielts_focus: boolean; source: string; status: 'new' | 'learning' | 'reviewing' | 'mastered'; stage: number; lapses: number; added_at: string; last_reviewed_at: string | null; due_at: string | null; interval_days: number
}
export interface VocabularyCounts { new_today: number; reviewed_today: number; due: number; unseen: number }
export interface VocabularySummary extends VocabularyCounts { total: number; statuses: Record<Word['status'], number>; topics: { topic: string; count: number }[]; daily_new_words: number; daily_review_words: number }
export interface PracticeCard { id: number; word: string; status: string; mode: string; details: Word; options: string[]; prompt: string; answer: string; hint: string }

export interface GrammarTopic { slug: string; title: string; position: number; exercises: number; answered: number; accuracy: number | null; own_errors: number }
export interface GrammarTopicDetail { slug: string; title: string; explanation: string; explanation_az: string; rules: string[]; examples: string[]; common_mistakes: string[][]; own_errors: GrammarError[]; ai_ready: boolean }
export interface Exercise { id: number; exercise_type: 'choice' | 'gap' | 'correction' | 'transformation'; difficulty: string; prompt: string; options: string[]; source: string }
export interface GrammarError { id: number; category: string; original: string; corrected: string; explanation: string; occurrences: number; first_seen_at: string; last_seen_at: string; resolved: boolean; topic_slug: string }
export interface ErrorTrend { category: string; count: number; before: number; after: number; rate_before: number | null; rate_after: number | null; trend: 'improving' | 'worsening' | 'stable' | 'not enough data' }

export interface PlanItem { title: string; skill: string; minutes: number; link: string }
export interface Task { id: number; title: string; notes: string; skill: string; link: string; minutes: number; scheduled_date: string; original_date: string; status: 'pending' | 'completed' | 'skipped'; completed_at: string | null; source: string }
export interface Recommendation { skill: string; title: string; reason: string; link: string; minutes: number }

export interface MockStage { skill: Skill; status: 'pending' | 'running' | 'assessing' | 'completed'; minutes: number; deadline?: string }
export interface MockSummary { id: number; title: string; kind: string; ielts_type: IeltsType; status: 'in_progress' | 'completed' | 'abandoned'; stage_index: number; started_at: string; completed_at: string | null; skills: Skill[]; bands: Partial<Record<Skill, number | null>>; overall: number | null }
export interface MockExam extends MockSummary {
  stages: MockStage[]; server_now: string; ai_ready: boolean; material: any
  report?: { results: { skill: Skill; raw_score: number | null; band: number | null; details: any; completed_at: string }[]; targets: Record<string, number>; recommendations: string[]; disclaimer: string }
}

export interface Report {
  from: string; to: string
  /** `_raw` values are not yet rounded to half bands. */
  bands: ({ date: string } & Record<Skill | 'overall' | `${Skill | 'overall'}_raw`, number | null>)[]
  daily: { date: string; minutes: number; exercises: number; reviews: number }[]
  exercise_totals: Record<string, number>; plan: { planned: number; completed: number; skipped: number }
  speaking: { date: string; band: number | null; method: string; id: number; part: number; wpm: number | null; words: number; fillers_per_100: number | null; long_pauses: number | null; fluency_coherence: number | null; lexical_resource: number | null; grammatical_range: number | null; pronunciation: number | null }[]
  writing: { date: string; band: number; method: string; id: number; task: number; category: string; words: number; task_achievement: number; coherence_cohesion: number; lexical_resource: number; grammatical_range: number }[]
  tests: { date: string; skill: 'listening' | 'reading'; raw: number; total: number; accuracy: number; band: number | null; minutes: number; mode: string; id: number }[]
  vocabulary: { date: string; saved: number; studied: number }[]; vocabulary_status: Record<string, number>
  grammar: { date: string; answered: number; accuracy: number }[]; grammar_topics: { slug: string; title: string; answered: number; accuracy: number }[]
  errors: { category: string; count: number }[]; error_trends: ErrorTrend[]; question_types: Record<'listening' | 'reading', TypeStat[]>
  recording_minutes: { date: string; minutes: number }[]; writing_words: { date: string; words: number }[]
  comparisons: Record<'week' | 'month', Record<'current' | 'previous', { from: string; to: string; minutes: number; exercises: number; reviews: number; new_words: number; bands: Partial<Record<Skill, number>>; accuracy: Record<string, number> }>>
}
export interface Dashboard {
  user: { display_name: string }; today: string; exam_date: string | null; days_left: number | null
  estimates: { skills: Record<Skill, { band: number | null; results: number; offline_only: boolean }>; overall: number | null; missing: Skill[] }
  first: Record<Skill | 'overall', number | null>; targets: Record<Skill | 'overall', number>; study_minutes: number; study_minutes_today: number
  exercises: { total: number; by_skill: Record<string, number> }; streak: { current: number; longest: number; active_today: boolean }
  recommendations: Recommendation[]; checklist: { tasks: Task[]; goals: { key: string; title: string; done: number; target: number; unit: string; link: string }[] }
  charts: Pick<Report, 'bands' | 'daily' | 'vocabulary' | 'grammar' | 'speaking' | 'writing' | 'vocabulary_status'>
}
export interface Backup { name: string; size_bytes: number; created_at: string; version: string; label: string; recordings: number }
