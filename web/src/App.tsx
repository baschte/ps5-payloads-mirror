import { useCallback, useEffect, useMemo, useState } from 'react';
import {
    getGitStatus,
    getTitle,
    gitPush,
    listPayloads,
    reorderPayloads,
    setPayloadHidden,
    setTitle,
    updateAll,
} from './api';
import { useAuth } from './auth/useAuth';
import { AddMirrorForm } from './components/AddMirrorForm';
import { PayloadTable } from './components/PayloadTable';
import { SchedulerPanel } from './components/SchedulerPanel';
import { Toast } from './components/Toast';
import type { ToastMessage } from './components/Toast';
import {
    IconCheck,
    IconExternal,
    IconMoon,
    IconPencil,
    IconSignOut,
    IconSun,
    IconSync,
    IconUpload,
    IconX,
    Logo,
} from './components/icons';
import { sortPayloads } from './sortPayloads';
import { useSortPreference } from './useSortPreference';
import { useTheme } from './useTheme';
import type { Payload } from './types';

export function App() {
    const [payloads, setPayloads] = useState<Payload[]>([]);
    const [loading, setLoading] = useState(true);
    const [updatingAll, setUpdatingAll] = useState(false);
    const [busyName, setBusyName] = useState<string | null>(null);
    const [toast, setToast] = useState<ToastMessage | null>(null);
    const [gitEnabled, setGitEnabled] = useState(false);
    const [gitPending, setGitPending] = useState(false);
    const [publishing, setPublishing] = useState(false);
    const [title, setTitleState] = useState('');
    const [editingTitle, setEditingTitle] = useState(false);
    const [titleDraft, setTitleDraft] = useState('');
    const [savingTitle, setSavingTitle] = useState(false);
    const { theme, toggle: toggleTheme } = useTheme();
    const { sort, toggle: toggleSort } = useSortPreference();
    // `status` is 'disabled' when this deployment has no credentials
    // configured — there is nothing to sign out of, so no button.
    const { status: authStatus, username, signOut } = useAuth();

    // `payloads` always holds the curated order the backend returned, so clearing
    // the sort restores it without a refetch. Only the rendered order is sorted.
    const visiblePayloads = useMemo(
        () => sortPayloads(payloads, sort),
        [payloads, sort]
    );

    // Categories already in use, offered as autocomplete suggestions on the
    // add/edit forms — derived from the loaded list, no separate endpoint.
    const knownCategories = useMemo(() => {
        const distinct = new Set<string>();
        for (const p of payloads) {
            const trimmed = p.category?.trim();
            if (trimmed) distinct.add(trimmed);
        }
        return [...distinct].sort((a, b) =>
            a.localeCompare(b, undefined, { sensitivity: 'base' })
        );
    }, [payloads]);

    const notify = useCallback((kind: ToastMessage['kind'], text: string) => {
        setToast({ kind, text });
    }, []);

    // Effect: synchronize local list with the backend on mount (external system).
    const refresh = useCallback(async () => {
        setLoading(true);
        try {
            setPayloads(await listPayloads());
        } catch (err) {
            notify(
                'error',
                err instanceof Error ? err.message : 'Failed to load mirrors.'
            );
        } finally {
            setLoading(false);
        }
    }, [notify]);

    useEffect(() => {
        void refresh();
    }, [refresh]);

    // Whether git-publish is configured, and whether there's anything to publish.
    const refreshGit = useCallback(async () => {
        try {
            const s = await getGitStatus();
            setGitEnabled(s.enabled);
            setGitPending(s.pending);
        } catch {
            setGitEnabled(false);
            setGitPending(false);
        }
    }, []);

    // Effect: re-check on mount and whenever the payload list changes (add /
    // update / remove / update-all / scheduled run all replace `payloads`).
    useEffect(() => {
        void refreshGit();
    }, [refreshGit, payloads]);

    // Effect: load the collection title on mount.
    useEffect(() => {
        getTitle()
            .then((t) => setTitleState(t.name))
            .catch(() => setTitleState(''));
    }, []);

    async function saveTitle() {
        const next = titleDraft.trim();
        if (!next) {
            setEditingTitle(false);
            return;
        }
        setSavingTitle(true);
        try {
            const saved = await setTitle(next);
            setTitleState(saved.name);
            setEditingTitle(false);
            notify('success', 'Title updated.');
            void refreshGit();
        } catch (err) {
            notify(
                'error',
                err instanceof Error ? err.message : 'Failed to update title.'
            );
        } finally {
            setSavingTitle(false);
        }
    }

    const anyBusy = updatingAll || busyName !== null || publishing;

    async function handlePublish() {
        setPublishing(true);
        try {
            const result = await gitPush();
            notify(result.pushed ? 'success' : 'info', result.message);
            void refreshGit();
        } catch (err) {
            notify(
                'error',
                err instanceof Error ? err.message : 'Publish failed.'
            );
        } finally {
            setPublishing(false);
        }
    }

    function handleAdded(payload: Payload) {
        notify('success', `Added ${payload.name} (${payload.version ?? '?'}).`);
        void refresh();
    }

    function handleUpdated(
        item: Payload,
        message: string,
        kind: 'success' | 'info' | 'error',
    ) {
        setPayloads((prev) =>
            prev.map((p) => (p.name === item.name ? item : p))
        );
        notify(kind, message);
    }

    function handleRemoved(name: string) {
        setPayloads((prev) => prev.filter((p) => p.name !== name));
        notify('success', `Removed ${name}.`);
    }

    async function handleUpdateAll() {
        setUpdatingAll(true);
        try {
            const results = await updateAll();
            const changed = results.filter((r) => r.updated).length;
            setPayloads(await listPayloads());
            const attention = results.filter((r) => r.status === 'attention');
            if (attention.length > 0) {
                notify(
                    'error',
                    `Updated ${changed} of ${results.length} mirrors. Needs attention: ` +
                        attention.map((r) => `${r.name} (${r.message})`).join(' ')
                );
                return;
            }
            notify(
                changed > 0 ? 'success' : 'info',
                changed > 0
                    ? `Updated ${changed} of ${results.length} mirrors.`
                    : `All ${results.length} mirrors already up to date.`
            );
        } catch (err) {
            notify(
                'error',
                err instanceof Error ? err.message : 'Update-all failed.'
            );
        } finally {
            setUpdatingAll(false);
        }
    }

    // Reorder is optimistic: the list is reordered locally immediately, the
    // bulk request fires in the background, and a failure reverts to the
    // order captured just before this drag started.
    function handleReorder(draggedName: string, targetName: string) {
        const previous = payloads;
        const draggedIndex = previous.findIndex((p) => p.name === draggedName);
        const targetIndex = previous.findIndex((p) => p.name === targetName);
        if (draggedIndex === -1 || targetIndex === -1) return;

        const reordered = [...previous];
        const [dragged] = reordered.splice(draggedIndex, 1);
        reordered.splice(targetIndex, 0, dragged);

        setPayloads(reordered);
        void reorderPayloads(reordered.map((p) => p.name)).catch((err) => {
            setPayloads(previous);
            notify(
                'error',
                err instanceof Error ? err.message : 'Failed to save the new order.'
            );
        });
    }

    async function handleToggleHidden(payload: Payload) {
        const nextHidden = !payload.hidden;
        try {
            const saved = await setPayloadHidden(payload.name, nextHidden);
            setPayloads((prev) =>
                prev.map((p) => (p.name === saved.name ? saved : p))
            );
            notify(
                'success',
                nextHidden ? `${payload.name} hidden.` : `${payload.name} shown.`
            );
        } catch (err) {
            notify(
                'error',
                err instanceof Error ? err.message : 'Failed to change visibility.'
            );
        }
    }

    return (
        <div className="mx-auto max-w-5xl px-5 py-10 md:py-14">
            <header className="animate-rise flex flex-wrap items-center justify-between gap-5">
                <div className="flex items-center gap-3.5">
                    <Logo />
                    <div>
                        {editingTitle ? (
                            <div className="flex items-center gap-2">
                                <input
                                    aria-label="Collection title"
                                    className="input h-10 max-w-xs font-display text-2xl font-bold"
                                    value={titleDraft}
                                    autoFocus
                                    maxLength={120}
                                    disabled={savingTitle}
                                    onChange={(e) => setTitleDraft(e.target.value)}
                                    onKeyDown={(e) => {
                                        if (e.key === 'Enter') void saveTitle();
                                        if (e.key === 'Escape') setEditingTitle(false);
                                    }}
                                />
                                <button
                                    type="button"
                                    className="btn btn-ghost h-10 w-10 !px-0"
                                    onClick={() => void saveTitle()}
                                    disabled={savingTitle}
                                    aria-label="Save title">
                                    <IconCheck className="h-4 w-4 text-brand-600 dark:text-brand-300" />
                                </button>
                                <button
                                    type="button"
                                    className="btn btn-ghost h-10 w-10 !px-0"
                                    onClick={() => setEditingTitle(false)}
                                    disabled={savingTitle}
                                    aria-label="Cancel">
                                    <IconX className="h-4 w-4" />
                                </button>
                            </div>
                        ) : (
                            <div className="group flex items-center gap-2">
                                <h1 className="font-display text-3xl font-bold leading-none tracking-tight text-ink">
                                    {title || 'Payloads Mirror'}
                                </h1>
                                <button
                                    type="button"
                                    className="rounded-lg p-1.5 text-faint opacity-0 transition hover:bg-paper hover:text-ink focus-visible:opacity-100 group-hover:opacity-100"
                                    onClick={() => {
                                        setTitleDraft(title);
                                        setEditingTitle(true);
                                    }}
                                    aria-label="Edit collection title"
                                    title="Edit title">
                                    <IconPencil className="h-4 w-4" />
                                </button>
                            </div>
                        )}
                        <p className="mt-1.5 text-[0.95rem] text-muted">
                            {loading
                                ? 'Loading…'
                                : `${payloads.length} PS5 payloads mirrored & kept fresh`}
                        </p>
                    </div>
                </div>

                <div className="flex items-center gap-2.5">
                    <a
                        href="/payloads.json"
                        target="_blank"
                        rel="noreferrer noopener"
                        className="btn btn-ghost btn-md font-mono"
                        title="Open the public payloads.json feed">
                        payloads.json
                        <IconExternal className="h-4 w-4" />
                    </a>
                    {gitEnabled && (
                        <button
                            type="button"
                            className="btn btn-ghost btn-md"
                            onClick={handlePublish}
                            disabled={anyBusy || loading || !gitPending}
                            title={
                                gitPending
                                    ? 'Commit & push payloads.json + README.md to GitHub'
                                    : 'Nothing to publish — no pending changes'
                            }>
                            <IconUpload
                                className={`h-4 w-4 ${publishing ? 'animate-pulse' : ''}`}
                            />
                            {publishing ? 'Publishing…' : 'Publish'}
                        </button>
                    )}
                    <button
                        type="button"
                        className="btn btn-ghost h-11 w-11 !px-0"
                        onClick={toggleTheme}
                        aria-label={
                            theme === 'dark'
                                ? 'Switch to light mode'
                                : 'Switch to dark mode'
                        }
                        title={theme === 'dark' ? 'Light mode' : 'Dark mode'}>
                        {theme === 'dark' ? (
                            <IconSun className="h-[1.15rem] w-[1.15rem]" />
                        ) : (
                            <IconMoon className="h-[1.15rem] w-[1.15rem]" />
                        )}
                    </button>
                    {authStatus === 'authed' && (
                        <button
                            type="button"
                            className="btn btn-ghost h-11 w-11 !px-0"
                            onClick={() => void signOut()}
                            aria-label="Sign out"
                            title={
                                username
                                    ? `Sign out (${username})`
                                    : 'Sign out'
                            }>
                            <IconSignOut className="h-[1.15rem] w-[1.15rem]" />
                        </button>
                    )}
                    <button
                        type="button"
                        className="btn btn-md btn-primary"
                        onClick={handleUpdateAll}
                        disabled={anyBusy || loading}>
                        <IconSync
                            className={`h-4 w-4 ${updatingAll ? 'animate-spin' : ''}`}
                        />
                        {updatingAll ? 'Updating…' : 'Update all'}
                    </button>
                </div>
            </header>

            <main className="mt-9 flex flex-col gap-6">
                <div className="grid gap-6 md:grid-cols-2">
                    <div
                        className="animate-rise"
                        style={{ animationDelay: '0.06s' }}>
                        <AddMirrorForm
                            onAdded={handleAdded}
                            onError={(m) => notify('error', m)}
                            knownCategories={knownCategories}
                        />
                    </div>
                    <div
                        className="animate-rise"
                        style={{ animationDelay: '0.12s' }}>
                        <SchedulerPanel
                            onError={(m) => notify('error', m)}
                            onRunComplete={(summary) => {
                                notify('info', `Scheduled update: ${summary}`);
                                void refresh();
                            }}
                        />
                    </div>
                </div>

                <section
                    className="animate-rise"
                    style={{ animationDelay: '0.18s' }}
                    aria-busy={loading}>
                    <div className="mb-3 flex items-center justify-between gap-3 px-1">
                        <h2 className="font-display text-xl font-semibold text-ink">
                            Mirrors
                        </h2>
                        <div className="flex items-center gap-3">
                            {!loading && (
                                <span className="text-sm text-faint">
                                    {payloads.length} total
                                </span>
                            )}
                        </div>
                    </div>
                    {loading ? (
                        <div className="card grid place-items-center px-6 py-16 text-muted">
                            Loading mirrors…
                        </div>
                    ) : (
                        <PayloadTable
                            payloads={visiblePayloads}
                            busyName={busyName}
                            sort={sort}
                            onToggleSort={toggleSort}
                            knownCategories={knownCategories}
                            onSetBusy={setBusyName}
                            onUpdated={handleUpdated}
                            onRemoved={handleRemoved}
                            onError={(m) => notify('error', m)}
                            onReorder={handleReorder}
                            onToggleHidden={(p) => void handleToggleHidden(p)}
                        />
                    )}
                </section>
            </main>

            <Toast toast={toast} onDismiss={() => setToast(null)} />
        </div>
    );
}
