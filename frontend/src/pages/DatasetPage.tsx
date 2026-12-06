import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Database,
  FileUp,
  FolderPlus,
  LoaderCircle,
  Plus,
  RefreshCw,
  Search,
  UploadCloud,
} from 'lucide-react'
import { ApiRequestError, apiRequest, jsonBody } from '../services/api'
import type {
  Dataset,
  DatasetCreatePayload,
  DatasetRecord,
  DatasetVersion,
  DatasetVersionCreatePayload,
  ImportResult,
  RecordPage,
} from '../types/api'
import './DatasetPage.css'

type DatasetForm = {
  slug: string
  name: string
  description: string
  source_name: string
  source_url: string
  license_name: string
  attribution_text: string
}

const emptyDatasetForm: DatasetForm = {
  slug: '', name: '', description: '', source_name: '', source_url: '',
  license_name: 'CC BY 4.0', attribution_text: '',
}

function getErrorMessage(error: unknown): string {
  if (error instanceof ApiRequestError && error.status === 403) {
    return 'This action requires administrator permissions for the QueueSure workspace.'
  }
  return error instanceof Error ? error.message : 'An unexpected error occurred.'
}

function formatDate(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleDateString(undefined, {
    year: 'numeric', month: 'short', day: 'numeric',
  })
}

export function DatasetPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [selectedDatasetId, setSelectedDatasetId] = useState('')
  const [versions, setVersions] = useState<DatasetVersion[]>([])
  const [selectedVersionId, setSelectedVersionId] = useState('')
  const [recordPage, setRecordPage] = useState<RecordPage | null>(null)
  const [recordSearch, setRecordSearch] = useState('')
  const [recordOffset, setRecordOffset] = useState(0)

  const [isLoadingDatasets, setIsLoadingDatasets] = useState(true)
  const [isLoadingVersions, setIsLoadingVersions] = useState(false)
  const [isLoadingRecords, setIsLoadingRecords] = useState(false)
  const [isCreatingDataset, setIsCreatingDataset] = useState(false)
  const [isCreatingVersion, setIsCreatingVersion] = useState(false)
  const [isImporting, setIsImporting] = useState(false)

  const [datasetForm, setDatasetForm] = useState<DatasetForm>(emptyDatasetForm)
  const [versionTag, setVersionTag] = useState('pilot-v1')
  const [versionNotes, setVersionNotes] = useState('')
  const [selectedFile, setSelectedFile] = useState<File | null>(null)
  const [showDatasetForm, setShowDatasetForm] = useState(false)
  const [showVersionForm, setShowVersionForm] = useState(false)
  const [notice, setNotice] = useState<{ type: 'success' | 'error'; message: string } | null>(null)
  const [pageError, setPageError] = useState<string | null>(null)

  const selectedDataset = datasets.find((dataset) => dataset.id === selectedDatasetId) ?? null
  const selectedVersion = versions.find((version) => version.id === selectedVersionId) ?? null

  const refreshDatasets = useCallback(async () => {
    setIsLoadingDatasets(true)
    setPageError(null)
    try {
      const result = await apiRequest<Dataset[]>('/datasets')
      setDatasets(result)
      setSelectedDatasetId((current) => current && result.some((item) => item.id === current)
        ? current
        : result[0]?.id ?? '')
    } catch (error) {
      setPageError(getErrorMessage(error))
    } finally {
      setIsLoadingDatasets(false)
    }
  }, [])

  const refreshVersions = useCallback(async () => {
    if (!selectedDatasetId) {
      setVersions([])
      setSelectedVersionId('')
      return
    }
    setIsLoadingVersions(true)
    try {
      const result = await apiRequest<DatasetVersion[]>(`/datasets/${selectedDatasetId}/versions`)
      setVersions(result)
      setSelectedVersionId((current) => current && result.some((item) => item.id === current)
        ? current
        : result[0]?.id ?? '')
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error) })
    } finally {
      setIsLoadingVersions(false)
    }
  }, [selectedDatasetId])

  const refreshRecords = useCallback(async () => {
    if (!selectedDatasetId || !selectedVersionId) {
      setRecordPage(null)
      return
    }
    setIsLoadingRecords(true)
    try {
      const params = new URLSearchParams({ limit: '25', offset: String(recordOffset) })
      const result = await apiRequest<RecordPage>(
        `/datasets/${selectedDatasetId}/versions/${selectedVersionId}/records?${params.toString()}`,
      )
      setRecordPage(result)
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error) })
      setRecordPage(null)
    } finally {
      setIsLoadingRecords(false)
    }
  }, [selectedDatasetId, selectedVersionId, recordOffset])

  useEffect(() => {
    void Promise.resolve().then(() => refreshDatasets())
  }, [refreshDatasets])

  useEffect(() => {
    void Promise.resolve().then(() => refreshVersions())
  }, [refreshVersions])

  useEffect(() => {
    void Promise.resolve().then(() => refreshRecords())
  }, [refreshRecords])

  const filteredRecords = useMemo(() => {
    const query = recordSearch.trim().toLowerCase()
    if (!query) return recordPage?.items ?? []
    return (recordPage?.items ?? []).filter((record) =>
      `${record.source_record_id} ${record.text} ${record.source_split} ${record.source_row_number}`
        .toLowerCase().includes(query),
    )
  }, [recordPage, recordSearch])

  async function handleCreateDataset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setIsCreatingDataset(true)
    setNotice(null)
    const payload: DatasetCreatePayload = {
      slug: datasetForm.slug.trim(),
      name: datasetForm.name.trim(),
      description: datasetForm.description.trim() || null,
      source_name: datasetForm.source_name.trim(),
      source_url: datasetForm.source_url.trim() || null,
      license_name: datasetForm.license_name.trim(),
      attribution_text: datasetForm.attribution_text.trim(),
    }
    try {
      const created = await apiRequest<Dataset>('/datasets', {
        method: 'POST', body: jsonBody(payload),
      })
      setNotice({ type: 'success', message: `Dataset “${created.name}” created successfully.` })
      setSelectedVersionId('')
      setRecordPage(null)
      setDatasetForm(emptyDatasetForm)
      setShowDatasetForm(false)
      await refreshDatasets()
      setSelectedDatasetId(created.id)
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error) })
    } finally {
      setIsCreatingDataset(false)
    }
  }

  async function handleCreateVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedDatasetId) return
    setIsCreatingVersion(true)
    setNotice(null)
    const payload: DatasetVersionCreatePayload = {
      version_tag: versionTag.trim(),
      notes: versionNotes.trim() || null,
    }
    try {
      const created = await apiRequest<DatasetVersion>(`/datasets/${selectedDatasetId}/versions`, {
        method: 'POST', body: jsonBody(payload),
      })
      setNotice({ type: 'success', message: `Version “${created.version_tag}” created successfully.` })
      setVersionNotes('')
      setShowVersionForm(false)
      await refreshVersions()
      setSelectedVersionId(created.id)
      setRecordOffset(0)
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error) })
    } finally {
      setIsCreatingVersion(false)
    }
  }

  async function handleImport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!selectedDatasetId || !selectedVersionId || !selectedFile) return
    setIsImporting(true)
    setNotice(null)
    const formData = new FormData()
    formData.append('file', selectedFile)
    try {
      const result = await apiRequest<ImportResult>(
        `/datasets/${selectedDatasetId}/versions/${selectedVersionId}/records/import`,
        { method: 'POST', body: formData },
      )
      setNotice({
        type: 'success',
        message: `Import completed: ${result.imported_count} records across ${result.intent_count} intent categories.`,
      })
      setSelectedFile(null)
      setRecordOffset(0)
      await refreshVersions()
      await refreshRecords()
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error) })
    } finally {
      setIsImporting(false)
    }
  }

  const importAllowed = selectedVersion?.status === 'draft' && selectedVersion.record_count === 0
  const pageCount = recordPage ? Math.max(1, Math.ceil(recordPage.total / recordPage.limit)) : 1
  const currentPage = recordPage ? Math.floor(recordPage.offset / recordPage.limit) + 1 : 1

  return (
    <div className="dataset-page">
      <section className="dataset-heading">
        <div>
          <div className="dataset-eyebrow"><Database size={14} /> DATA MANAGEMENT</div>
          <h1>Datasets</h1>
          <p>Register source datasets, create immutable versions, import prepared records and inspect dataset content.</p>
        </div>
        <button className="dataset-button dataset-button--primary" onClick={() => setShowDatasetForm((value) => !value)}>
          <Plus size={16} /> {showDatasetForm ? 'Close form' : 'New dataset'}
        </button>
      </section>

      {notice && (
        <div className={`dataset-notice dataset-notice--${notice.type}`} role="status">
          {notice.type === 'success' ? <CheckCircle2 size={16} /> : <span aria-hidden="true">!</span>}
          <span>{notice.message}</span>
          <button onClick={() => setNotice(null)} aria-label="Dismiss message">×</button>
        </div>
      )}
      {pageError && <div className="dataset-notice dataset-notice--error" role="alert">{pageError}</div>}

      {showDatasetForm && (
        <section className="dataset-panel dataset-form-panel">
          <div className="dataset-panel-heading">
            <div><span className="dataset-section-kicker">DATASET REGISTRATION</span><h2>Create dataset</h2></div>
          </div>
          <form className="dataset-form-grid" onSubmit={handleCreateDataset}>
            <label>Dataset name<input value={datasetForm.name} onChange={(event) => setDatasetForm({ ...datasetForm, name: event.target.value })} required minLength={2} maxLength={160} placeholder="BANKING77" /></label>
            <label>Slug<input value={datasetForm.slug} onChange={(event) => setDatasetForm({ ...datasetForm, slug: event.target.value.toLowerCase().replace(/\s+/g, '-') })} required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" minLength={2} maxLength={80} placeholder="banking77" /></label>
            <label>Source name<input value={datasetForm.source_name} onChange={(event) => setDatasetForm({ ...datasetForm, source_name: event.target.value })} required minLength={2} maxLength={160} placeholder="PolyAI" /></label>
            <label>Source URL<input type="url" value={datasetForm.source_url} onChange={(event) => setDatasetForm({ ...datasetForm, source_url: event.target.value })} placeholder="https://example.com/dataset" /></label>
            <label>License<input value={datasetForm.license_name} onChange={(event) => setDatasetForm({ ...datasetForm, license_name: event.target.value })} required minLength={2} maxLength={120} /></label>
            <label className="dataset-form-grid__wide">Description<textarea value={datasetForm.description} onChange={(event) => setDatasetForm({ ...datasetForm, description: event.target.value })} rows={2} placeholder="Describe the dataset and its intended use." /></label>
            <label className="dataset-form-grid__wide">Attribution text<textarea value={datasetForm.attribution_text} onChange={(event) => setDatasetForm({ ...datasetForm, attribution_text: event.target.value })} required minLength={5} rows={2} placeholder="Required source attribution and license notice." /></label>
            <div className="dataset-form-actions dataset-form-grid__wide">
              <button type="button" className="dataset-button dataset-button--secondary" onClick={() => setShowDatasetForm(false)}>Cancel</button>
              <button type="submit" className="dataset-button dataset-button--primary" disabled={isCreatingDataset}>{isCreatingDataset && <LoaderCircle className="dataset-spinner" size={15} />} Create dataset</button>
            </div>
          </form>
        </section>
      )}

      <section className="dataset-summary-grid">
        <article className="dataset-summary-card"><span>Registered datasets</span><strong>{datasets.length}</strong><small>Available to your account</small></article>
        <article className="dataset-summary-card"><span>Versions in selected dataset</span><strong>{versions.length}</strong><small>{selectedDataset?.name ?? 'No dataset selected'}</small></article>
        <article className="dataset-summary-card"><span>Records in selected version</span><strong>{selectedVersion?.record_count ?? '—'}</strong><small>{selectedVersion?.version_tag ?? 'Select a version'}</small></article>
      </section>

      <section className="dataset-workspace-grid">
        <article className="dataset-panel dataset-selector-panel">
          <div className="dataset-panel-heading">
            <div><span className="dataset-section-kicker">SOURCE CATALOG</span><h2>Dataset library</h2></div>
            <button className="dataset-icon-button" onClick={() => void refreshDatasets()} aria-label="Refresh datasets" title="Refresh"><RefreshCw size={15} /></button>
          </div>
          {isLoadingDatasets ? <div className="dataset-loading"><LoaderCircle className="dataset-spinner" size={18} /> Loading datasets…</div>
            : datasets.length === 0 ? <div className="dataset-empty"><Database size={22} /><strong>No datasets yet</strong><span>Create a dataset to begin managing versions and records.</span></div>
              : <div className="dataset-list">{datasets.map((dataset) => (
                <button key={dataset.id} className={`dataset-list-item ${selectedDatasetId === dataset.id ? 'is-selected' : ''}`} onClick={() => { setSelectedDatasetId(dataset.id); setSelectedVersionId(''); setRecordOffset(0); setRecordPage(null) }}>
                  <span className="dataset-list-item__icon"><Database size={16} /></span>
                  <span className="dataset-list-item__copy"><strong>{dataset.name}</strong><small>{dataset.slug} · {dataset.source_name}</small></span>
                  <ArrowRight size={15} />
                </button>
              ))}</div>}
        </article>

        <article className="dataset-panel dataset-detail-panel">
          <div className="dataset-panel-heading">
            <div><span className="dataset-section-kicker">DATASET DETAILS</span><h2>{selectedDataset?.name ?? 'Select a dataset'}</h2></div>
            {selectedDataset && <span className="dataset-status">Registered</span>}
          </div>
          {selectedDataset ? <>
            <div className="dataset-detail-grid">
              <div><span>Source</span><strong>{selectedDataset.source_name}</strong></div>
              <div><span>License</span><strong>{selectedDataset.license_name}</strong></div>
              <div><span>Created</span><strong>{formatDate(selectedDataset.created_at)}</strong></div>
              <div><span>Slug</span><strong>{selectedDataset.slug}</strong></div>
            </div>
            {selectedDataset.description && <p className="dataset-description">{selectedDataset.description}</p>}
            {selectedDataset.source_url && <a className="dataset-source-link" href={selectedDataset.source_url} target="_blank" rel="noreferrer">Open source reference <ArrowDownToLine size={13} /></a>}
            <div className="dataset-inline-heading"><div><span className="dataset-section-kicker">VERSION CONTROL</span><h3>Dataset versions</h3></div><button className="dataset-button dataset-button--secondary" onClick={() => setShowVersionForm((value) => !value)}><FolderPlus size={14} /> New version</button></div>
            {showVersionForm && <form className="dataset-version-form" onSubmit={handleCreateVersion}>
              <label>Version tag<input value={versionTag} onChange={(event) => setVersionTag(event.target.value)} minLength={3} maxLength={80} pattern="[A-Za-z0-9][A-Za-z0-9._-]*" required /></label>
              <label>Notes<input value={versionNotes} onChange={(event) => setVersionNotes(event.target.value)} placeholder="Version notes (optional)" /></label>
              <button type="submit" className="dataset-button dataset-button--primary" disabled={isCreatingVersion}>{isCreatingVersion ? 'Creating…' : 'Create version'}</button>
            </form>}
            {isLoadingVersions ? <div className="dataset-loading"><LoaderCircle className="dataset-spinner" size={17} /> Loading versions…</div>
              : versions.length === 0 ? <p className="dataset-muted">No versions created for this dataset.</p>
                : <div className="dataset-version-list">{versions.map((version) => (
                  <button key={version.id} className={`dataset-version-item ${selectedVersionId === version.id ? 'is-selected' : ''}`} onClick={() => { setSelectedVersionId(version.id); setRecordOffset(0) }}>
                    <span><strong>{version.version_tag}</strong><small>{version.record_count} records · {version.intent_count} intents</small></span>
                    <span className={`dataset-version-status dataset-version-status--${version.status}`}>{version.status}</span>
                  </button>
                ))}</div>}
          </> : <div className="dataset-empty"><Database size={22} /><strong>Dataset details will appear here</strong><span>Select a dataset from the library.</span></div>}
        </article>
      </section>

      <section className="dataset-panel dataset-import-panel">
        <div className="dataset-panel-heading">
          <div><span className="dataset-section-kicker">DATA INGESTION</span><h2>Import prepared CSV</h2><p>Imports are accepted only for empty draft versions. Maximum file size: 10 MB.</p></div>
          <span className="dataset-import-icon"><UploadCloud size={20} /></span>
        </div>
        {selectedVersion ? <form className="dataset-import-form" onSubmit={handleImport}>
          <div className="dataset-import-target"><span>Selected target</span><strong>{selectedDataset?.name} / {selectedVersion.version_tag}</strong><small>Status: {selectedVersion.status} · {selectedVersion.record_count} existing records</small></div>
          <label className="dataset-file-picker"><FileUp size={17} /><span>{selectedFile?.name ?? 'Choose a UTF-8 CSV file'}</span><input type="file" accept=".csv,text/csv" onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)} /></label>
          <button type="submit" className="dataset-button dataset-button--primary" disabled={!selectedFile || !importAllowed || isImporting}>{isImporting ? <><LoaderCircle className="dataset-spinner" size={15} /> Importing…</> : <><FileUp size={15} /> Import CSV</>}</button>
          {!importAllowed && <small className="dataset-muted">Choose an empty draft version to enable CSV import.</small>}
        </form> : <div className="dataset-empty dataset-empty--compact"><FileUp size={20} /><span>Select a dataset version before importing a CSV.</span></div>}
      </section>

      <section className="dataset-panel dataset-record-panel">
        <div className="dataset-panel-heading dataset-record-heading">
          <div><span className="dataset-section-kicker">RECORD EXPLORER</span><h2>Imported records</h2><p>Reference intent labels are intentionally not returned by the backend record endpoint.</p></div>
          <label className="dataset-record-search"><Search size={14} /><input value={recordSearch} onChange={(event) => setRecordSearch(event.target.value)} placeholder="Search this page…" /></label>
        </div>
        {!selectedVersion ? <div className="dataset-empty dataset-empty--compact">Select an imported dataset version to inspect its records.</div>
          : isLoadingRecords ? <div className="dataset-loading"><LoaderCircle className="dataset-spinner" size={18} /> Loading records…</div>
            : !recordPage || recordPage.items.length === 0 ? <div className="dataset-empty dataset-empty--compact">No records are available in this version yet.</div>
              : <>
                <div className="dataset-table-wrap"><table className="dataset-table"><thead><tr><th>Source record ID</th><th>Customer query</th><th>Split</th><th>Source row</th></tr></thead><tbody>
                  {filteredRecords.map((record: DatasetRecord) => <tr key={record.id}><td><code>{record.source_record_id}</code></td><td className="dataset-query-cell">{record.text}</td><td><span className="dataset-split-pill">{record.source_split}</span></td><td>{record.source_row_number}</td></tr>)}
                </tbody></table></div>
                {filteredRecords.length === 0 && <div className="dataset-muted dataset-no-results">No records match this page search.</div>}
                <div className="dataset-pagination"><span>Showing {recordPage.total === 0 ? 0 : recordPage.offset + 1}–{Math.min(recordPage.offset + recordPage.items.length, recordPage.total)} of {recordPage.total} records</span><div><button className="dataset-button dataset-button--secondary" disabled={recordOffset <= 0 || isLoadingRecords} onClick={() => setRecordOffset(Math.max(0, recordOffset - 25))}><ArrowLeft size={14} /> Previous</button><span>Page {currentPage} of {pageCount}</span><button className="dataset-button dataset-button--secondary" disabled={!recordPage || recordOffset + recordPage.limit >= recordPage.total || isLoadingRecords} onClick={() => setRecordOffset(recordOffset + 25)}>Next <ArrowRight size={14} /></button></div></div>
              </>}
      </section>
    </div>
  )
}
