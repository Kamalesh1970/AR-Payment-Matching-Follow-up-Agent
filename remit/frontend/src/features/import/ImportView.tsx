import { useState } from 'react'
import { FileSpreadsheet, Upload } from 'lucide-react'
import { api } from '../../api/client'
import { useInvalidateAll } from '../../hooks/useRemitQueries'
import type { ImportReport } from '../../types'

interface Props {
  onToast: (msg: string, type?: 'success' | 'error' | 'info') => void
}

export function ImportView({ onToast }: Props) {
  const invalidate = useInvalidateAll()
  const [kind, setKind] = useState<'invoices' | 'bank-statement'>('bank-statement')
  const [report, setReport] = useState<ImportReport | null>(null)
  const [uploading, setUploading] = useState(false)

  const handleFile = async (file: File) => {
    setUploading(true)
    try {
      const res = await api.importCsv(kind, file)
      setReport(res)
      await invalidate()
      onToast(`Imported ${res.inserted} row(s)`)
    } catch (err) {
      onToast(err instanceof Error ? err.message : 'Import failed', 'error')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="space-y-5 max-w-3xl">
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <div>
          <h2 className="text-base font-semibold text-slate-900">CSV Ingestion</h2>
          <p className="text-xs text-slate-500">
            Upload invoices or bank statements. Duplicate UTRs and identical rows are automatically skipped.
          </p>
        </div>

        <div className="flex gap-2">
          <button
            onClick={() => setKind('bank-statement')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              kind === 'bank-statement'
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            Bank Statement CSV
          </button>
          <button
            onClick={() => setKind('invoices')}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border ${
              kind === 'invoices'
                ? 'bg-indigo-600 text-white border-indigo-600'
                : 'bg-white text-slate-700 border-slate-300'
            }`}
          >
            Invoices CSV
          </button>
        </div>

        <label
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            const f = e.dataTransfer.files?.[0]
            if (f) void handleFile(f)
          }}
          className="flex flex-col items-center justify-center border-2 border-dashed border-slate-300 rounded-xl p-10 cursor-pointer hover:border-indigo-400 hover:bg-indigo-50/30 transition"
        >
          <Upload className="w-8 h-8 text-indigo-600 mb-2" />
          <p className="text-sm font-medium text-slate-700">
            {uploading ? 'Uploading and validating...' : 'Drop CSV file here or click to browse'}
          </p>
          <p className="text-xs text-slate-500 mt-1">
            {kind === 'bank-statement'
              ? 'Columns: external_ref, amount, payer_name, note, txn_date'
              : 'Columns: invoice_no, customer_name, amount, issue_date, due_date, status'}
          </p>
          <input
            type="file"
            accept=".csv,text/csv"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0]
              if (f) void handleFile(f)
            }}
          />
        </label>
      </div>

      {report && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-sm space-y-3">
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <FileSpreadsheet className="w-4 h-4 text-indigo-600" />
            Validation Report
          </div>
          <div className="flex gap-4 text-xs">
            <span className="px-2.5 py-1 rounded bg-emerald-50 text-emerald-700 font-medium">
              Inserted: {report.inserted}
            </span>
            <span className="px-2.5 py-1 rounded bg-slate-100 text-slate-700 font-medium">
              Skipped / Duplicates: {report.duplicates ?? report.skipped ?? 0}
            </span>
            <span className="px-2.5 py-1 rounded bg-rose-50 text-rose-700 font-medium">
              Errors: {report.errors.length}
            </span>
          </div>
          {report.errors.length > 0 && (
            <ul className="text-xs text-rose-700 space-y-1 bg-rose-50 p-3 rounded-lg border border-rose-200">
              {report.errors.map((err, i) => (
                <li key={i}>
                  Row {err.row}: {err.error}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

