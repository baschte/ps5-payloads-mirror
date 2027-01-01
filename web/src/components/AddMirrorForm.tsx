import { useState } from "react";
import { addPayload } from "../api";
import { ApiError } from "../types";
import type { Candidate, Payload } from "../types";
import { IconPlus } from "./icons";
import { CandidatePicker } from "./CandidatePicker";
import { IconPicker } from "./IconPicker";

interface AddMirrorFormProps {
  onAdded: (payload: Payload) => void;
  onError: (message: string) => void;
  /** Categories already in use across the current mirror list, offered as suggestions. */
  knownCategories: string[];
}

/** Controlled form to add a new mirror from an upstream release URL. */
export function AddMirrorForm({ onAdded, onError, knownCategories }: AddMirrorFormProps) {
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("");
  const [icon, setIcon] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [chosen, setChosen] = useState<Candidate | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!url.trim() || submitting) return;
    if (candidates && !chosen) return;

    setSubmitting(true);
    try {
      const payload = await addPayload({
        url: url.trim(),
        title: title.trim(),
        description: description.trim(),
        category: category.trim() || null,
        asset_name: chosen?.asset_name ?? null,
        extract_file: chosen?.member_name ?? null,
        icon,
      });
      onAdded(payload);
      setUrl("");
      setTitle("");
      setDescription("");
      setCategory("");
      setIcon(null);
      setCandidates(null);
      setChosen(null);
    } catch (err) {
      if (err instanceof ApiError && err.status === 422 && err.candidates) {
        // Release has multiple plausible files: surface the choices and ask again.
        setCandidates(err.candidates);
        onError(err.message);
      } else {
        onError(err instanceof Error ? err.message : "Failed to add mirror.");
      }
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="card flex h-full flex-col p-6" onSubmit={handleSubmit}>
      <div className="mb-5 flex items-center gap-2.5">
        <span className="grid h-9 w-9 place-items-center rounded-xl bg-brand-50 text-brand-600 dark:text-brand-300">
          <IconPlus className="h-5 w-5" />
        </span>
        <h2 className="font-display text-lg font-semibold text-ink">Add mirror</h2>
      </div>

      <div className="flex flex-1 flex-col gap-4">
        <div>
          <label className="label" htmlFor="mirror-url">
            Release URL
          </label>
          <input
            id="mirror-url"
            type="url"
            required
            className="input"
            placeholder="https://github.com/owner/repo/releases"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            disabled={submitting}
          />
        </div>

        <div>
          <label className="label" htmlFor="mirror-title">
            Title <span className="font-normal text-faint">(optional)</span>
          </label>
          <input
            id="mirror-title"
            type="text"
            className="input"
            placeholder="Defaults to the repo name"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            disabled={submitting}
          />
        </div>

        <div>
          <label className="label" htmlFor="mirror-desc">
            Description <span className="font-normal text-faint">(optional)</span>
          </label>
          <input
            id="mirror-desc"
            type="text"
            className="input"
            placeholder="What does this payload do?"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            disabled={submitting}
          />
        </div>

        <div>
          <label className="label" htmlFor="mirror-category">
            Category <span className="font-normal text-faint">(optional)</span>
          </label>
          <input
            id="mirror-category"
            type="text"
            className="input"
            list="category-suggestions"
            placeholder="e.g. Networking"
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            disabled={submitting}
          />
          <datalist id="category-suggestions">
            {knownCategories.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </div>

        <IconPicker
          id="mirror-icon"
          value={icon}
          onChange={setIcon}
          onError={onError}
          name={title}
          disabled={submitting}
        />

        {candidates && (
          <CandidatePicker
            id="mirror-candidate"
            candidates={candidates}
            value={chosen}
            onChange={setChosen}
            disabled={submitting}
          />
        )}
      </div>

      <button
        type="submit"
        className="btn btn-md btn-primary mt-5 w-full"
        disabled={submitting || (candidates !== null && !chosen)}
      >
        {submitting ? "Adding…" : "Add mirror"}
      </button>
    </form>
  );
}
