import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { startAnalysis, uploadDataset } from '../api/client'
import { FileUpload } from '../components/FileUpload'
import { useSession } from '../state/session'

export function UploadPage() {
  const navigate = useNavigate()
  const { setUpload, setJob } = useSession()
  const [file, setFile] = useState<File | null>(null)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const onUpload = async () => {
    if (!file) return
    setUploading(true)
    setError(null)
    try {
      const meta = await uploadDataset(file)
      setUpload(meta)
      const job = await startAnalysis(meta.file_id)
      setJob(job)
      navigate('/analysis')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed')
    } finally {
      setUploading(false)
    }
  }

  return (
    <main className="mx-auto max-w-3xl px-4 py-10 sm:px-6">
      <FileUpload
        file={file}
        onFileChange={setFile}
        onUpload={onUpload}
        uploading={uploading}
        error={error}
      />
    </main>
  )
}
