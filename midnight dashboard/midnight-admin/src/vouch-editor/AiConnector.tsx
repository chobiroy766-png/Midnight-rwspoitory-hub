import { useEffect, useState } from 'react';
import { Check, Copy, KeyRound, Trash2 } from 'lucide-react';
import { mcpConnector, type McpConnector } from '../api/client';
import { RelTime, Spinner } from '../components/ui/basics';
import { Modal } from '../components/ui/overlays';
import { cn } from '../lib/format';
import { useToast } from '../lib/toast';

const CLIENTS = [
  {
    id: 'claude', label: 'Claude',
    steps: [
      'Open claude.ai (or the Claude desktop app) → Settings → Connectors.',
      'Click "Add custom connector", name it "Midnight cards" and paste the link.',
      'In a chat, turn the connector on in the tools menu and ask for a card, for example: "Design a dark gold vouch card with the helper avatar big on the left".',
    ],
  },
  {
    id: 'chatgpt', label: 'ChatGPT',
    steps: [
      'Open ChatGPT → Settings → Apps & Connectors → Advanced settings and turn on Developer mode.',
      'Back in Apps & Connectors click "Create", name it "Midnight cards", paste the link and pick "No authentication".',
      'In a chat pick Developer mode in the + menu, select the connector and ask for a card.',
    ],
  },
  {
    id: 'code', label: 'Claude Code',
    steps: ['Run this once in a terminal:', 'claude mcp add --transport http midnight-cards <link>'],
  },
] as const;

export function AiConnector({ open, onClose }: { open: boolean; onClose: () => void }) {
  const toast = useToast();
  const [info, setInfo] = useState<McpConnector | null>(null);
  const [busy, setBusy] = useState(false);
  const [link, setLink] = useState('');
  const [copied, setCopied] = useState(false);
  const [client, setClient] = useState<(typeof CLIENTS)[number]['id']>('claude');

  useEffect(() => {
    if (!open) return;
    mcpConnector.get().then(setInfo, (e) => toast.apiError(e, 'Could not load the connector'));
  }, [open]);

  const create = async () => {
    setBusy(true);
    try {
      const res = await mcpConnector.create();
      setInfo(res);
      setLink(`${window.location.origin}/api/mcp/${res.token}`);
    } catch (e) { toast.apiError(e, 'Could not make a link'); }
    setBusy(false);
  };

  const revoke = async () => {
    setBusy(true);
    try {
      setInfo(await mcpConnector.revoke());
      setLink('');
      toast.success('Link switched off', 'Connected AIs lose access right away.');
    } catch (e) { toast.apiError(e, 'Could not switch it off'); }
    setBusy(false);
  };

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { toast.info('Copy it by hand', 'Your browser blocked the clipboard.'); }
  };

  const steps = CLIENTS.find((c) => c.id === client)!.steps;

  return (
    <Modal open={open} onClose={onClose} title="Design with Claude or ChatGPT" size="lg">
      <p className="text-sm text-muted">
        Connect an AI to this editor. It can build cards, render previews with real vouches, pull in the server's chest
        and boss pictures or images from the web, save drafts and designs here, and publish when you tell it to.
      </p>

      <div className="mt-4 rounded-2xl border border-white/[0.08] bg-white/[0.03] p-4">
        {!info ? <Spinner className="h-4 w-4" /> : link ? (
          <>
            <div className="text-[13px] font-medium">Your connector link</div>
            <div className="mt-2 flex gap-2">
              <input readOnly value={link} onFocus={(e) => e.currentTarget.select()} className="input min-w-0 flex-1 font-mono text-xs" />
              <button type="button" className="btn btn-sm" onClick={copy}>{copied ? <Check className="h-4 w-4" /> : <Copy className="h-4 w-4" />} Copy</button>
            </div>
            <p className="mt-2 text-[12px] text-brand-orange">Shown only once. Anyone with this link can change the vouch cards, so keep it private.</p>
          </>
        ) : info.active ? (
          <div className="flex flex-wrap items-center gap-3">
            <KeyRound className="h-4 w-4 text-st-open" />
            <div className="flex-1 text-[13px]">
              <div className="font-medium">A link is active (ends in …{info.hint})</div>
              <div className="text-muted">
                Made <RelTime unix={info.created_at} />{info.last_used ? <> · last used <RelTime unix={info.last_used} /></> : ' · not used yet'}
              </div>
            </div>
            <button type="button" className="btn btn-sm" disabled={busy} onClick={create}>New link</button>
            <button type="button" className="btn btn-sm btn-danger" disabled={busy} onClick={revoke}><Trash2 className="h-4 w-4" /> Switch off</button>
          </div>
        ) : (
          <div className="flex flex-wrap items-center gap-3">
            <div className="flex-1 text-[13px] text-muted">No link yet. Making one gives you a private URL to paste into Claude or ChatGPT.</div>
            <button type="button" className="btn btn-primary btn-sm" disabled={busy} onClick={create}>{busy ? <Spinner className="h-3.5 w-3.5" /> : <KeyRound className="h-4 w-4" />} Make a link</button>
          </div>
        )}
        {info?.active && !link && <p className="mt-2 text-[12px] text-muted">A new link replaces the old one, so you'd paste it again in your AI.</p>}
      </div>

      <div className="mt-5">
        <div className="flex gap-1">
          {CLIENTS.map((c) => (
            <button key={c.id} type="button" onClick={() => setClient(c.id)}
              className={cn('rounded-lg px-3 py-1.5 text-[13px]', client === c.id ? 'bg-white/[0.1] text-white' : 'text-muted hover:text-white')}>{c.label}</button>
          ))}
        </div>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-[13px] text-white/85">
          {steps.map((s) => <li key={s} className={s.startsWith('claude mcp') ? 'list-none -ml-5 font-mono text-xs text-muted' : ''}>{s.replace('<link>', link || '<your link>')}</li>)}
        </ol>
        <p className="mt-4 text-[12px] text-muted">
          What the AI saves shows up here: drafts load into the editor, designs land in Templates → Saved designs. Nothing goes live until you, or the AI on your request, publish it.
        </p>
      </div>
    </Modal>
  );
}
