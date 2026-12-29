import { useState } from 'react'

/** Runs the save, keeps the server's error message if it fails. */
export function useSubmit() {
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string>()
  async function run(save: () => Promise<unknown>): Promise<boolean> {
    setSaving(true)
    setError(undefined)
    try {
      await save()
      return true
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Something went wrong')
      return false
    } finally {
      setSaving(false)
    }
  }
  return { saving, error, run }
}
