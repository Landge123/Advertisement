import { useMemo, useRef, useState, type ChangeEvent } from 'react'
import {
  AlertCircle, CheckCircle2, FileUp, RefreshCw, Upload,
  X, ArrowRight, Users,
} from 'lucide-react'
import { api, getApiError } from '../lib/api'

interface ContactList {
  id: string
  name: string
}

interface Props {
  lists: ContactList[]
  onClose: () => void
  onImported: (message: string) => void
}

interface UploadResult {
  id: string
  original_filename: string
  file_type: string
  file_size: number
  total_records: number
  available_columns: string[]
  status: string
}

interface PreviewRecord {
  row_number: number
  full_name: string | null
  phone_number: string | null
  email: string | null
  is_valid: boolean
  errors: string[]
}

interface PreviewResult {
  upload_id: string
  total_records: number
  valid_records: number
  invalid_records: number
  duplicate_records: number
  preview_limit: number
  available_columns: string[]
  records: PreviewRecord[]
}

interface ImportResult {
  created: number
  skipped_duplicates: number
  skipped_invalid: number
  total_records: number
  contact_list: string | null
}

type Mapping = {
  full_name: string
  phone_number: string
  email: string
}

const ACCEPTED_FILES = '.csv,.xlsx,.txt,.docx,.pdf,.json'

function guessColumn(columns: string[], terms: string[]) {
  return columns.find((column) =>
    terms.some((term) => column.toLowerCase().replace(/[\s_-]/g, '').includes(term)),
  ) || ''
}

function formatSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export default function ContactImportModal({
  lists,
  onClose,
  onImported,
}: Props) {
  const fileInput = useRef<HTMLInputElement>(null)
  const [file, setFile] = useState<File | null>(null)
  const [upload, setUpload] = useState<UploadResult | null>(null)
  const [preview, setPreview] = useState<PreviewResult | null>(null)
  const [mapping, setMapping] = useState<Mapping>({
    full_name: '',
    phone_number: '',
    email: '',
  })
  const [contactListId, setContactListId] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dragging, setDragging] = useState(false)
  const [completed, setCompleted] = useState<ImportResult | null>(null)

  const columns = upload?.available_columns || preview?.available_columns || []

  const canPreview = useMemo(
    () => Boolean(upload && (mapping.phone_number || mapping.email)),
    [upload, mapping],
  )

  function selectFile(selected: File | null) {
    setError('')
    setPreview(null)
    setUpload(null)
    setMapping({ full_name: '', phone_number: '', email: '' })

    if (!selected) {
      setFile(null)
      return
    }

    const extension = selected.name.split('.').pop()?.toLowerCase()
    const supported = ['csv', 'xlsx', 'txt', 'docx', 'pdf', 'json']

    if (!extension || !supported.includes(extension)) {
      setError('Unsupported file. Choose CSV, XLSX, TXT, DOCX, PDF or JSON.')
      setFile(null)
      return
    }

    if (selected.size > 20 * 1024 * 1024) {
      setError('The file exceeds the 20 MB upload limit.')
      setFile(null)
      return
    }

    setFile(selected)
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    selectFile(event.target.files?.[0] || null)
  }

  async function uploadFile() {
    if (!file) return

    setBusy(true)
    setError('')

    try {
      const formData = new FormData()
      formData.append('file', file)

      const response = await api.post<UploadResult>(
        '/api/v1/imports/uploads',
        formData,
        { headers: { 'Content-Type': 'multipart/form-data' } },
      )

      setUpload(response.data)
      const available = response.data.available_columns || []
      setMapping({
        full_name: guessColumn(available, ['fullname', 'name', 'contactname']),
        phone_number: guessColumn(available, ['phonenumber', 'mobile', 'phone', 'whatsapp']),
        email: guessColumn(available, ['email', 'emailaddress']),
      })
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setBusy(false)
    }
  }

  async function previewFile() {
    if (!upload || !canPreview) return

    setBusy(true)
    setError('')

    try {
      const response = await api.post<PreviewResult>(
        `/api/v1/imports/${upload.id}/preview`,
        { column_mapping: mapping },
      )

      setPreview(response.data)

      const available = response.data.available_columns || []
      setMapping((current) => ({
        full_name: current.full_name || guessColumn(available, ['fullname', 'name', 'contactname']),
        phone_number: current.phone_number || guessColumn(available, ['phonenumber', 'mobile', 'phone', 'whatsapp']),
        email: current.email || guessColumn(available, ['email', 'emailaddress']),
      }))
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setBusy(false)
    }
  }

  async function confirmImport() {
    if (!upload || !preview) return

    if (!window.confirm(
      `Import ${preview.valid_records.toLocaleString('en-IN')} valid contacts? Invalid records and duplicates will be skipped.`,
    )) return

    setBusy(true)
    setError('')

    try {
      const response = await api.post<ImportResult>(
        `/api/v1/imports/${upload.id}/confirm`,
        {
          confirm: true,
          column_mapping: mapping,
          contact_list_id: contactListId || null,
        },
      )

      setCompleted(response.data)
      onImported(
        `Import completed: ${response.data.created} contacts created, ${response.data.skipped_duplicates} duplicates skipped, ${response.data.skipped_invalid} invalid records skipped.`,
      )
    } catch (err) {
      setError(getApiError(err))
    } finally {
      setBusy(false)
    }
  }

  function changeMapping(field: keyof Mapping, value: string) {
    setMapping((current) => ({ ...current, [field]: value }))
    setPreview(null)
  }

  return (
    <div className="modal-backdrop import-backdrop" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !busy) onClose()
    }}>
      <section className="module-modal import-modal" role="dialog" aria-modal="true" aria-labelledby="import-title">
        <div className="module-modal-heading">
          <div>
            <span className="eyebrow">AUDIENCE MANAGEMENT</span>
            <h2 id="import-title">Import contacts</h2>
            <p>Upload a file, map its columns, review records and confirm.</p>
          </div>
          <button className="modal-close" onClick={onClose} disabled={busy} aria-label="Close import">
            <X size={19} />
          </button>
        </div>

        {error && <div className="error-banner"><AlertCircle size={16} />{error}</div>}

        {completed ? (
          <div className="import-complete">
            <CheckCircle2 size={36} />
            <h3>Import completed</h3>
            <p>{completed.created.toLocaleString('en-IN')} contacts added successfully.</p>
            <div className="import-result-grid">
              <div><strong>{completed.total_records}</strong><span>Total rows</span></div>
              <div><strong>{completed.created}</strong><span>Created</span></div>
              <div><strong>{completed.skipped_duplicates}</strong><span>Duplicates</span></div>
              <div><strong>{completed.skipped_invalid}</strong><span>Invalid</span></div>
            </div>
            {completed.contact_list && <p>Added to list: <strong>{completed.contact_list}</strong></p>}
            <button className="primary-button" onClick={onClose}>Done</button>
          </div>
        ) : (
          <>
            <div className="import-steps">
              <span className={!upload ? 'current' : 'done'}>1. Upload</span>
              <ArrowRight size={14} />
              <span className={upload ? (!preview ? 'current' : 'done') : ''}>2. Map & preview</span>
              <ArrowRight size={14} />
              <span className={preview ? 'current' : ''}>3. Confirm</span>
            </div>

            {!upload && (
              <div className="import-upload-stage">
                <div
                  className={`import-dropzone ${dragging ? 'dragging' : ''}`}
                  onDragOver={(event) => { event.preventDefault(); setDragging(true) }}
                  onDragLeave={() => setDragging(false)}
                  onDrop={(event) => {
                    event.preventDefault()
                    setDragging(false)
                    selectFile(event.dataTransfer.files?.[0] || null)
                  }}
                >
                  <div className="import-file-icon"><FileUp size={26} /></div>
                  <strong>Choose a contact file</strong>
                  <span>Drag and drop your file here, or browse your computer.</span>
                  <button type="button" className="secondary-button" onClick={() => fileInput.current?.click()}>
                    Browse files
                  </button>
                  <input
                    ref={fileInput}
                    type="file"
                    accept={ACCEPTED_FILES}
                    onChange={handleFileChange}
                    hidden
                  />
                  <small>CSV, XLSX, TXT, DOCX, PDF or JSON · Maximum 20 MB</small>
                </div>

                {file && (
                  <div className="import-selected-file">
                    <FileUp size={19} />
                    <div><strong>{file.name}</strong><span>{formatSize(file.size)}</span></div>
                    <button type="button" onClick={() => selectFile(null)} aria-label="Remove selected file"><X size={16} /></button>
                  </div>
                )}

                <div className="import-note">
                  <AlertCircle size={16} />
                  Scanned PDFs require OCR and are not supported. Word support is for DOCX files.
                </div>

                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={onClose}>Cancel</button>
                  <button type="button" className="primary-button" onClick={() => void uploadFile()} disabled={!file || busy}>
                    {busy ? <><RefreshCw size={15} className="spin" /> Uploading...</> : <><Upload size={15} /> Upload file</>}
                  </button>
                </div>
              </div>
            )}

            {upload && !preview && (
              <div className="import-mapping-stage">
                <div className="import-selected-file">
                  <FileUp size={19} />
                  <div>
                    <strong>{upload.original_filename}</strong>
                    <span>{upload.total_records.toLocaleString('en-IN')} records · {formatSize(upload.file_size)}</span>
                  </div>
                  <CheckCircle2 size={18} />
                </div>

                <div className="import-stage-heading">
                  <h3>Map your columns</h3>
                  <p>Choose which source columns contain each contact field.</p>
                </div>

                <div className="import-mapping-grid">
                  <label>Full name <span>Optional</span>
                    <select value={mapping.full_name} onChange={(event) => changeMapping('full_name', event.target.value)}>
                      <option value="">Do not import</option>
                      {columns.map((column) => <option key={column} value={column}>{column}</option>)}
                    </select>
                  </label>
                  <label>Phone number <span>Required if no email</span>
                    <select value={mapping.phone_number} onChange={(event) => changeMapping('phone_number', event.target.value)}>
                      <option value="">Do not import</option>
                      {columns.map((column) => <option key={column} value={column}>{column}</option>)}
                    </select>
                  </label>
                  <label>Email address <span>Required if no phone</span>
                    <select value={mapping.email} onChange={(event) => changeMapping('email', event.target.value)}>
                      <option value="">Do not import</option>
                      {columns.map((column) => <option key={column} value={column}>{column}</option>)}
                    </select>
                  </label>
                </div>

                {columns.length === 0 && (
                  <div className="import-note"><AlertCircle size={16} />No columns were detected in this file.</div>
                )}

                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={onClose}>Cancel</button>
                  <button type="button" className="primary-button" onClick={() => void previewFile()} disabled={!canPreview || busy}>
                    {busy ? 'Checking records...' : 'Preview records'}
                  </button>
                </div>
              </div>
            )}

            {preview && (
              <div className="import-preview-stage">
                <div className="import-stage-heading">
                  <h3>Review import</h3>
                  <p>All rows were checked. The table shows up to {preview.preview_limit} records.</p>
                </div>

                <div className="import-stats">
                  <div><strong>{preview.total_records.toLocaleString('en-IN')}</strong><span>Total</span></div>
                  <div><strong>{preview.valid_records.toLocaleString('en-IN')}</strong><span>Valid</span></div>
                  <div><strong>{preview.duplicate_records.toLocaleString('en-IN')}</strong><span>Duplicates</span></div>
                  <div><strong>{preview.invalid_records.toLocaleString('en-IN')}</strong><span>Invalid</span></div>
                </div>

                <div className="import-preview-table-wrap">
                  <table className="import-preview-table">
                    <thead><tr><th>Row</th><th>Name</th><th>Phone</th><th>Email</th><th>Validation</th></tr></thead>
                    <tbody>
                      {preview.records.map((record) => (
                        <tr key={record.row_number}>
                          <td>{record.row_number}</td>
                          <td>{record.full_name || '—'}</td>
                          <td>{record.phone_number || '—'}</td>
                          <td>{record.email || '—'}</td>
                          <td>
                            {record.is_valid
                              ? <span className="import-valid"><CheckCircle2 size={13} />Valid</span>
                              : <span className="import-invalid" title={record.errors.join('; ')}><AlertCircle size={13} />{record.errors.join(', ')}</span>}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <label className="import-list-select">
                  <span><Users size={15} /> Add imported contacts to a list (optional)</span>
                  <select value={contactListId} onChange={(event) => setContactListId(event.target.value)}>
                    <option value="">Do not assign to a list</option>
                    {lists.map((list) => <option key={list.id} value={list.id}>{list.name}</option>)}
                  </select>
                </label>

                <div className="import-note">
                  <AlertCircle size={16} />
                  Only valid records will be created. Duplicate phone numbers and invalid records are skipped. Consent is not granted by importing.
                </div>

                <div className="modal-actions">
                  <button type="button" className="secondary-button" onClick={() => setPreview(null)} disabled={busy}>Back to mapping</button>
                  <button type="button" className="primary-button" onClick={() => void confirmImport()} disabled={busy || preview.valid_records === 0}>
                    {busy ? 'Importing...' : `Import ${preview.valid_records.toLocaleString('en-IN')} contacts`}
                  </button>
                </div>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  )
}


