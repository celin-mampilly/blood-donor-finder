import { useEffect, useState } from "react";
import { Link, useOutletContext } from "react-router-dom";
import { fetchBadges } from "./donorApi";
import "./badges.css";

function MedalIcon({ earned }) {
  const main = earned ? "#b91c1c" : "#6b7280";
  const dark = earned ? "#7f1d1d" : "#4b5563";
  return (
    <svg viewBox="0 0 48 48" width="40" height="40" aria-hidden="true">
      <path d="M14 4h8l4 12h-8z" fill={main} opacity="0.9" />
      <path d="M34 4h-8l-4 12h8z" fill={dark} opacity="0.9" />
      <circle cx="24" cy="30" r="13" fill={main} />
      <circle cx="24" cy="30" r="9.5" fill="none" stroke="#fff" strokeOpacity="0.6" strokeWidth="1.5" />
      <polygon
        points="24,24.5 25.35,28.14 29.23,28.3 26.19,30.71 27.23,34.45 24,32.3 20.77,34.45 21.83,30.71 18.77,28.3 22.65,28.14"
        fill="#fff"
      />
    </svg>
  );
}

function LockIcon() {
  return (
    <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
      <rect x="5" y="11" width="14" height="10" rx="2.5" fill="currentColor" />
      <path d="M8 11V8a4 4 0 0 1 8 0v3" fill="none" stroke="currentColor" strokeWidth="2.4" />
    </svg>
  );
}

export default function BadgesPage() {
  const { donations } = useOutletContext();
  const [data, setData] = useState(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    fetchBadges()
      .then((d) => {
        if (!cancelled) {
          setData(d);
          setError(false);
        }
      })
      .catch(() => {
        if (!cancelled) setError(true);
      });
    return () => {
      cancelled = true;
    };
  }, [donations.length]);

  if (error && !data) {
    return (
      <>
        <div className="page-head">
          <div>
            <h1>Badges</h1>
          </div>
        </div>
        <p className="notice notice--warn">Badges could not be loaded right now. Please try again.</p>
      </>
    );
  }

  if (!data) {
    return (
      <>
        <div className="page-head">
          <div>
            <h1>Badges</h1>
          </div>
        </div>
        <p>Loading your badges...</p>
      </>
    );
  }

  const { donationCount, badges } = data;
  const earnedCount = badges.filter((b) => b.earned).length;
  const nextBadge = badges.find((b) => !b.earned);
  const overallPct = nextBadge ? Math.min(100, Math.round((donationCount / nextBadge.threshold) * 100)) : 100;

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Badges</h1>
          <p>Milestones for every confirmed donation. Thank you for showing up.</p>
        </div>
      </div>

      <section className="bp-hero">
        <div className="bp-hero__count">
          <strong>{donationCount}</strong>
          <span>{donationCount === 1 ? "Confirmed donation" : "Confirmed donations"}</span>
        </div>
        <div className="bp-hero__next">
          {nextBadge ? (
            <>
              <p>
                <strong>
                  {nextBadge.remaining} more {nextBadge.remaining === 1 ? "donation" : "donations"}
                </strong>{" "}
                to your {nextBadge.title.toLowerCase()} badge
              </p>
              <div className="bp-bar" role="progressbar" aria-valuenow={overallPct} aria-valuemin={0} aria-valuemax={100}>
                <span style={{ width: `${overallPct}%` }} />
              </div>
            </>
          ) : (
            <p>
              <strong>You have earned every milestone.</strong> Thank you for being an inspiration.
            </p>
          )}
        </div>
        <div className="bp-hero__earned">
          <strong>
            {earnedCount}/{badges.length}
          </strong>
          <span>Badges earned</span>
        </div>
      </section>

      <div className="bp-list">
        {badges.map((b) => (
          <article key={b.key} className={`bp-row${b.earned ? " bp-row--earned" : " bp-row--locked"}`}>
            <div className="bp-row__icon">
              <MedalIcon earned={b.earned} />
            </div>
            <div className="bp-row__text">
              <h2>{b.title}</h2>
              <p>{b.description}</p>
            </div>
            <div className="bp-row__action">
              {b.earned ? (
                <Link to={`/donor/certificate/${b.key}`} className="bp-btn">
                  Download certificate
                </Link>
              ) : (
                <span className="bp-pill">
                  <LockIcon />
                  {b.remaining} more to go ({donationCount} of {b.threshold})
                </span>
              )}
            </div>
          </article>
        ))}
      </div>

      <p className="bp-note">
        Badges recognise donations confirmed by a hospital or a blood camp. They are a thank-you, not a medical record.
      </p>
    </>
  );
}