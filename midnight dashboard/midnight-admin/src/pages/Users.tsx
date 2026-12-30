import { useNavigate } from 'react-router-dom';
import { UserSearch as UserSearchIcon } from 'lucide-react';
import { EmptyState, PageHeader } from '../components/ui/basics';
import { UserSearch } from '../components/ui/pickers';

export default function Users() {
  const navigate = useNavigate();
  return (
    <>
      <PageHeader title="Users" subtitle="Look up any customer by name or Discord ID" />
      <div className="glass flex flex-col gap-4 p-5">
        <UserSearch autoFocus onPick={(u) => navigate(`/users/${u.id}`)} placeholder="Name, display name or Discord ID…" />
        <EmptyState icon={<UserSearchIcon className="h-5 w-5" />} title="Find a customer" body="See their tickets, vouches, message cooldown and blacklist status." className="py-12" />
      </div>
    </>
  );
}
