export interface Compensation {
  minimum: string | null;
  maximum: string | null;
  currency: string | null;
  period: string | null;
  raw: string | null;
}

export interface TimelineEvent {
  id: number;
  event_type: string;
  occurred_on: string;
  notes: string;
}

export interface LetterAttachment {
  lang: string;
  name: string;
  recipient: string;
  attached: boolean;
}

export interface Application {
  id: number;
  company_name: string | null;
  title: string;
  employment_type: string | null;
  source: string | null;
  recruiter_name: string | null;
  compensation: Compensation | null;
  chances: string | null;
  notes: string;
  favorite: boolean;
  status: string;
  anchor_date: string | null;
  applied_on: string | null;
  last_event_on: string | null;
  events: TimelineEvent[];
  letters?: LetterAttachment[];
  created_at: string;
  updated_at: string;
}

export interface Summary {
  total: number;
  by_status: Record<string, number>;
  by_chances: Record<string, number>;
  sources: string[];
}

export interface Person {
  id: number;
  given_name: string;
  family_name: string;
  email: string | null;
  phone: string | null;
  linkedin: string | null;
  github: string | null;
  address: string | null;
  shared_cv: boolean;
}

export interface PeopleState {
  users: Person[];
  active_id: number;
  people_section: boolean;
}

export function personName(person: Pick<Person, "given_name" | "family_name"> | null | undefined): string {
  const name = [person?.given_name, person?.family_name].filter(Boolean).join(" ");
  return name || "Person";
}

export interface Meta {
  schema_version: number;
  sample_csv: string | null;
  application_count: number;
}

export interface ImportResult {
  imported: number;
  skipped: number;
  failed: number;
  errors: Array<{ row: number; message: string }>;
}

export interface Draft {
  company_name: string;
  title: string;
  recruiter_name: string;
  employment_type: string;
  source: string;
  chances: string;
  compensation_text: string;
  notes: string;
  favorite: boolean;
}
