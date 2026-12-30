import { Link } from 'react-router-dom';
import { Compass } from 'lucide-react';
import { EmptyState } from '../components/ui/basics';

export default function NotFound() {
  return (
    <div className="glass">
      <EmptyState icon={<Compass className="h-5 w-5" />} title="Page not found" body="This link doesn’t point to anything in Midnight Admin." action={<Link to="/" className="btn btn-primary">Back to overview</Link>} />
    </div>
  );
}
