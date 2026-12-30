const RENAMED: [string, string][] = [
  ['lucent:last-user', 'midnight:last-user'],
  ['lucent:desktop-alerts', 'midnight:desktop-alerts'],
  ['lucent:queue-view', 'midnight:queue-view'],
  ['lucent-card-studio', 'midnight-card-studio'],
];

export function migrateStorage() {
  try {
    for (const [from, to] of RENAMED) {
      const old = localStorage.getItem(from);
      if (old === null) continue;
      if (localStorage.getItem(to) === null) localStorage.setItem(to, old);
      localStorage.removeItem(from);
    }
  } catch {  }
}
