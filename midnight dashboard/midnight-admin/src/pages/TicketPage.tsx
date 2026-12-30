import { Link, useParams } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { TicketDetailView } from '../components/TicketDetail';
import { EmptyState } from '../components/ui/basics';

export default function TicketPage() {
  const { id } = useParams();
  const n = Number(id);
  return (
    <>
      <Link to="/tickets" className="inline-flex items-center gap-1.5 self-start text-[13px] text-muted hover:text-white"><ArrowLeft className="h-4 w-4" />Tickets</Link>
      <div className="glass overflow-hidden">
        {Number.isInteger(n) && n > 0 ? <TicketDetailView key={n} id={n} fullPage /> : <EmptyState title="Invalid ticket number" />}
      </div>
    </>
  );
}
