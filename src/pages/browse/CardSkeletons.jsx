// First load only: placeholders shaped like the real cards. Later loads keep the old cards, dimmed.
export default function CardSkeletons({ count = 8 }) {
  return (
    <div className="br-grid" aria-busy="true" aria-label="Loading listings">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="br-skeleton" aria-hidden="true"><div /><span /><span /></div>
      ))}
    </div>
  );
}
