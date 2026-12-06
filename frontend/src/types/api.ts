export interface ApiErrorShape {
  detail?: string | { message?: string } | Array<{ msg?: string; loc?: (string | number)[] }>
}

export interface UserIdentity {
  user_id: string
  email: string | null
}

export interface Dataset {
  id: string
  slug: string
  name: string
  description: string | null
  source_name: string
  source_url: string | null
  license_name: string
  attribution_text: string
  created_by: string
  created_at: string
}

export interface DatasetVersion {
  id: string
  dataset_id: string
  version_tag: string
  status: string
  notes: string | null
  record_count: number
  intent_count: number
  created_by: string
  created_at: string
  imported_at: string | null
}

export interface DatasetRecord {
  id: string
  source_record_id: string
  text: string
  source_split: string
  source_row_number: number
}

export interface RecordPage {
  total: number
  limit: number
  offset: number
  items: DatasetRecord[]
}

export interface ImportResult {
  dataset_version_id: string
  status: string
  imported_count: number
  intent_count: number
}

export interface DatasetCreatePayload {
  slug: string
  name: string
  description: string | null
  source_name: string
  source_url: string | null
  license_name: string
  attribution_text: string
}

export interface DatasetVersionCreatePayload {
  version_tag: string
  notes: string | null
}
