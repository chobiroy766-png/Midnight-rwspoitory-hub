import { useEffect, useState } from 'react';
import { CheckCircle2, Clock3, LogOut, ShieldAlert, ShieldCheck, Star, Users } from 'lucide-react';
import { getPublicSummary, login, logout } from '../api/client';
import type { PublicSummary, UserRef } from '../api/types';
import { Avatar } from '../components/ui/basics';
import { BrandMark } from '../components/layout/AppShell';
import { forgetUser, rememberedUser, type Remembered } from '../lib/auth';
import { fmtNum } from '../lib/format';

const LEVEL: Record<string, string> = { admin: 'Admin', helper: 'Helper', member: 'Member' };
const rtf = new Intl.RelativeTimeFormat('en', { numeric: 'auto' });

function ago(unix: number) {
  const s = Math.floor(Date.now() / 1000) - unix;
  if (s < 3600) return rtf.format(-Math.max(1, Math.round(s / 60)), 'minute');
  if (s < 86400) return rtf.format(-Math.round(s / 3600), 'hour');
  if (s < 86400 * 30) return rtf.format(-Math.round(s / 86400), 'day');
  return rtf.format(-Math.round(s / (86400 * 30)), 'month');
}

function greeting(h: number) {
  if (h >= 5 && h < 12) return 'Good morning';
  if (h >= 12 && h < 18) return 'Good afternoon';
  if (h >= 18 && h < 23) return 'Good evening';
  return 'Up late';
}

function useClock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30000);
    return () => clearInterval(t);
  }, []);
  return now;
}

function useSummary() {
  const [data, setData] = useState<PublicSummary | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () => getPublicSummary().then((d) => alive && setData(d), () => {});
    load();
    const t = setInterval(load, 60000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  return data;
}

function Aurora() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
      <div className="absolute inset-0 bg-[#03050A]" />
      <div className="absolute -left-[12%] top-[-18%] h-[70vh] w-[70vh] rounded-full bg-[#0A84FF] opacity-[0.28] blur-[120px] motion-safe:animate-drift" />
      <div className="absolute bottom-[-22%] right-[-8%] h-[75vh] w-[75vh] rounded-full bg-[#5E5CE6] opacity-[0.22] blur-[130px] motion-safe:animate-drift [animation-delay:-8s]" />
      <div className="absolute left-[38%] top-[42%] h-[40vh] w-[40vh] rounded-full bg-[#64D2FF] opacity-[0.08] blur-[110px] motion-safe:animate-drift [animation-delay:-14s]" />
      <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-white/20 to-transparent" />
    </div>
  );
}

function DiscordMark({ size = 22 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M20.3 4.4A19.8 19.8 0 0 0 15.4 3l-.6 1.3a18.4 18.4 0 0 0-5.6 0L8.6 3a19.7 19.7 0 0 0-4.9 1.5C.6 9.1-.3 13.7.1 18.2a19.9 19.9 0 0 0 6 3l1.3-2a12.9 12.9 0 0 1-2-1l.5-.4a14.2 14.2 0 0 0 12.2 0l.5.4c-.6.4-1.3.7-2 1l1.3 2a19.8 19.8 0 0 0 6-3c.5-5.2-.9-9.7-3.6-13.8ZM8.3 15.5c-1.2 0-2.2-1.1-2.2-2.4s1-2.4 2.2-2.4 2.2 1.1 2.2 2.4-1 2.4-2.2 2.4Zm7.4 0c-1.2 0-2.2-1.1-2.2-2.4s1-2.4 2.2-2.4 2.2 1.1 2.2 2.4-1 2.4-2.2 2.4Z" />
    </svg>
  );
}

function RingAvatar({ user, size = 92 }: { user: UserRef; size?: number }) {
  return (
    <span className="relative flex items-center justify-center" style={{ width: size + 14, height: size + 14 }}>
      <span aria-hidden="true" className="absolute -inset-4 rounded-full bg-[#0A84FF] opacity-25 blur-2xl" />
      <span aria-hidden="true" className="absolute inset-0 rounded-full motion-safe:animate-[spin_9s_linear_infinite]" style={{ background: 'conic-gradient(from 0deg, #0A84FF, #64D2FF, #5E5CE6, #0A84FF)' }} />
      <span aria-hidden="true" className="absolute inset-[3px] rounded-full bg-[#070B16]" />
      <span className="relative"><Avatar user={user} size={size} /></span>
    </span>
  );
}

function LiveStat({ icon: Icon, value, label, live, tone }: { icon: typeof Users; value: React.ReactNode; label: string; live?: boolean; tone: string }) {
  return (
    <div className="glass flex min-w-0 flex-1 flex-col gap-1.5 rounded-[18px] px-4 py-3.5 text-left">
      <span className="flex items-center gap-1.5 text-[11px] font-medium text-muted">
        {live ? (
          <span className="relative flex h-2 w-2"><span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-st-open opacity-60" /><span className="relative inline-flex h-2 w-2 rounded-full bg-st-open" /></span>
        ) : <Icon className="h-3.5 w-3.5" style={{ color: tone }} />}
        {label}
      </span>
      <span className="tnum text-[22px] font-bold leading-none tracking-tight text-white">{value}</span>
    </div>
  );
}

function DiscordButton({ children }: { children: React.ReactNode }) {
  return (
    <button type="button" onClick={() => login()}
      className="flex h-[52px] w-full items-center justify-center gap-2.5 rounded-2xl border border-white/15 bg-gradient-to-b from-[#6B77F5] to-[#5865F2] text-[15px] font-semibold text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.3),0_14px_30px_-10px_rgba(88,101,242,0.75)] transition hover:brightness-110 active:scale-[0.99]">
      <DiscordMark /> {children}
    </button>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-screen items-center justify-center overflow-hidden px-4 py-10 sm:px-8">
      <Aurora />
      <div className="relative w-full max-w-[1080px]">{children}</div>
    </div>
  );
}

export function LoginPage() {
  const now = useClock();
  const s = useSummary();
  const [me, setMe] = useState<Remembered | null>(() => rememberedUser());
  const first = me?.display_name.split(/\s+/)[0];
  const time = new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' }).format(now);

  return (
    <Shell>
      <div className="grid items-center gap-10 lg:grid-cols-[1.15fr_1fr] lg:gap-16">
        <section className="flex flex-col gap-7 text-center lg:text-left">
          <span className="glass-bar inline-flex w-fit items-center gap-2.5 self-center rounded-full py-1.5 pl-1.5 pr-4 text-[13px] font-medium lg:self-start">
            {s?.icon_url ? <img src={s.icon_url} alt="" className="h-7 w-7 rounded-full" /> : <BrandMark size={28} radius={14} glow="none" />}
            <span className="text-white">{s?.name ?? 'Midnight Carry'}</span>
            {s?.members ? <span className="tnum text-muted">· {fmtNum(s.members)} members</span> : null}
          </span>
          <div className="flex flex-col gap-4">
            <h1 className="text-[40px] font-bold leading-[1.05] tracking-[-0.03em] text-white sm:text-[54px]">
              {greeting(now.getHours())}{first ? <>,<br /><span className="bg-gradient-to-r from-[#8EC5FF] via-[#64D2FF] to-[#A5A3FF] bg-clip-text text-transparent">{first}.</span></> : '.'}
            </h1>
            <p className="mx-auto max-w-[470px] text-[15px] leading-relaxed text-[#B4BCCD] lg:mx-0">
              {me
                ? me.level === 'admin' ? 'The queue, your helpers and every ticket are right where you left them.'
                  : me.level === 'helper' ? 'Your queue is waiting. See who needs a carry and pick up where you stopped.'
                    : 'Your carries, your level and your next ticket are right where you left them.'
                : 'See who carries the community, track your tickets and know exactly when your next carry is ready.'}
            </p>
          </div>
          <div className="flex flex-col gap-2.5 sm:flex-row">
            <LiveStat icon={Users} live value={s ? fmtNum(s.helpers_online) : '–'} label="helpers on duty" tone="#30D158" />
            <LiveStat icon={CheckCircle2} value={s ? fmtNum(s.carries_today) : '–'} label="carries today" tone="#5E9BFF" />
            <LiveStat icon={Star} value={s?.rating ? `${s.rating.toFixed(2)}★` : '–'} label="average rating" tone="#F1C45A" />
          </div>
          <p className="flex items-center justify-center gap-1.5 text-xs text-muted lg:justify-start">
            <Clock3 className="h-3.5 w-3.5" />
            It’s {time} where you are{s ? <> · {fmtNum(s.waiting)} waiting in the queue right now</> : null}
          </p>
        </section>

        <section className="glass-pop relative mx-auto flex w-full max-w-[420px] flex-col items-center gap-6 overflow-hidden rounded-[30px] px-7 py-9 text-center sm:px-9">
          <span aria-hidden="true" className="pointer-events-none absolute inset-x-10 top-0 h-px bg-gradient-to-r from-transparent via-white/40 to-transparent" />
          {me ? (
            <>
              <RingAvatar user={me} />
              <div className="flex flex-col gap-1">
                <p className="text-[13px] font-medium text-muted">Welcome back</p>
                <h2 className="text-2xl font-bold tracking-tight text-white">{me.display_name}</h2>
                <p className="text-xs text-muted">@{me.name}{me.level ? ` · ${LEVEL[me.level]}` : ''} · last here {ago(me.at)}</p>
              </div>
              <DiscordButton>Continue as {first}</DiscordButton>
              <button type="button" onClick={() => { forgetUser(); setMe(null); }} className="text-xs font-medium text-muted transition hover:text-white">
                Not you? Use another account
              </button>
            </>
          ) : (
            <>
              <span className="relative">
                <span aria-hidden="true" className="absolute -inset-5 rounded-full bg-[#0A84FF] opacity-30 blur-2xl" />
                {s?.icon_url ? <img src={s.icon_url} alt="" className="relative h-[84px] w-[84px] rounded-[24px] ring-1 ring-white/15" /> : <span className="relative block"><BrandMark size={84} radius={24} glow="none" /></span>}
              </span>
              <div className="flex flex-col gap-1.5">
                <h2 className="text-2xl font-bold tracking-tight text-white">Sign in</h2>
                <p className="text-sm leading-relaxed text-[#B4BCCD]">Use your Discord account from the {s?.name ?? 'Midnight'} server. You only see what your role allows.</p>
              </div>
              <DiscordButton>Continue with Discord</DiscordButton>
            </>
          )}
          <div className="divider-fade w-full" />
          <p className="flex items-center gap-2 text-left text-[11.5px] leading-relaxed text-muted">
            <ShieldCheck className="h-4 w-4 shrink-0 text-st-open" />
            Secure Discord login. We only get your name and avatar, never your password.
          </p>
        </section>
      </div>
    </Shell>
  );
}

export function NoAccessPage({ user }: { user: UserRef | null }) {
  return (
    <Shell>
      <section className="glass-pop mx-auto flex w-full max-w-[440px] flex-col items-center gap-6 rounded-[30px] px-7 py-9 text-center sm:px-9">
        {user ? <RingAvatar user={user} size={76} /> : (
          <span className="flex h-16 w-16 items-center justify-center rounded-[20px] border border-danger/40 bg-danger/15 text-danger-soft">
            <ShieldAlert className="h-8 w-8" />
          </span>
        )}
        <div className="flex flex-col gap-2">
          <h1 className="text-2xl font-bold tracking-tight text-white">{user ? `Almost there, ${user.display_name.split(/\s+/)[0]}` : 'No access yet'}</h1>
          <p className="text-sm leading-relaxed text-[#B4BCCD]">
            Your account doesn’t have access yet. You need to be on the Midnight server with the member role. Get the role, then log in again.
          </p>
        </div>
        <div className="flex w-full flex-col gap-2">
          <button type="button" onClick={() => login()} className="btn btn-primary h-11 w-full rounded-2xl">I have the role now, try again</button>
          <button type="button" onClick={() => { forgetUser(); logout(); }} className="btn h-11 w-full rounded-2xl"><LogOut className="h-4 w-4" /> Log out</button>
        </div>
      </section>
    </Shell>
  );
}
