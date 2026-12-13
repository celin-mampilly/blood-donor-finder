import { useEffect, useState } from "react";
import { Link, useOutletContext, useParams } from "react-router-dom";
import { jsPDF } from "jspdf";
import { fetchBadges } from "./donorApi";
import { formatDate } from "./donorData";
import "./certificate.css";

// A short reference number built from the name, badge and date (a label, not a security code)
function referenceNumber(name, key, earnedOn) {
  const text = `${name}|${key}|${earnedOn}`;
  let h = 0;
  for (let i = 0; i < text.length; i += 1) h = (h * 31 + text.charCodeAt(i)) >>> 0;
  const year = earnedOn ? earnedOn.slice(0, 4) : new Date().getFullYear();
  return `BDF-${year}-${String(h % 100000).padStart(5, "0")}`;
}

function milestoneText(threshold) {
  return threshold === 1
    ? "their first confirmed blood donation, confirmed by a hospital or blood camp."
    : `${threshold} confirmed blood donations, each confirmed by a hospital or blood camp.`;
}

// Draws the certificate straight into a landscape A4 PDF and saves it
function downloadPdf({ name, badge, dateText, refNo }) {
  const doc = new jsPDF({ orientation: "landscape", unit: "mm", format: "a4" });
  const W = 297;
  const H = 210;
  const cx = W / 2;

  // Red frame, cream page, thin gold inner line
  doc.setFillColor(185, 28, 28);
  doc.rect(0, 0, W, H, "F");
  doc.setFillColor(255, 253, 248);
  doc.rect(6, 6, W - 12, H - 12, "F");
  doc.setDrawColor(212, 166, 74);
  doc.setLineWidth(0.8);
  doc.rect(11, 11, W - 22, H - 22);

  // Brand
  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(185, 28, 28);
  doc.text("BLOOD DONOR FINDER", cx, 30, { align: "center" });

  // Title
  doc.setFont("times", "bold");
  doc.setFontSize(36);
  doc.setTextColor(127, 29, 29);
  doc.text("Certificate of Appreciation", cx, 52, { align: "center" });

  doc.setFont("times", "italic");
  doc.setFontSize(14);
  doc.setTextColor(107, 114, 128);
  doc.text("This certificate is proudly presented to", cx, 68, { align: "center" });

  // Name (font shrinks for long names so it always fits)
  let nameSize = 34;
  doc.setFont("times", "bold");
  doc.setTextColor(31, 41, 55);
  doc.setFontSize(nameSize);
  while (doc.getTextWidth(name) > 220 && nameSize > 16) {
    nameSize -= 2;
    doc.setFontSize(nameSize);
  }
  doc.text(name, cx, 92, { align: "center" });
  const half = doc.getTextWidth(name) / 2 + 10;
  doc.setDrawColor(212, 166, 74);
  doc.setLineWidth(0.6);
  doc.line(cx - half, 97, cx + half, 97);

  // Body text
  doc.setFont("times", "normal");
  doc.setFontSize(14);
  doc.setTextColor(31, 41, 55);
  const lines = doc.splitTextToSize(
    `in sincere appreciation of ${milestoneText(badge.threshold)} Thank you for giving your time and care to help others.`,
    190
  );
  doc.text(lines, cx, 112, { align: "center", lineHeightFactor: 1.5 });

  // Badge pill
  doc.setFont("helvetica", "bold");
  doc.setFontSize(13);
  const pillW = doc.getTextWidth(badge.title) + 22;
  doc.setFillColor(185, 28, 28);
  doc.roundedRect(cx - pillW / 2, 138, pillW, 11, 5.5, 5.5, "F");
  doc.setTextColor(255, 255, 255);
  doc.text(badge.title, cx, 145.2, { align: "center" });

  // Date and certificate number
  doc.setFont("times", "bold");
  doc.setFontSize(14);
  doc.setTextColor(31, 41, 55);
  doc.text(dateText, cx - 60, 170, { align: "center" });
  doc.text(refNo, cx + 60, 170, { align: "center" });
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(107, 114, 128);
  doc.text("DATE EARNED", cx - 60, 176, { align: "center" });
  doc.text("CERTIFICATE NUMBER", cx + 60, 176, { align: "center" });

  // Note
  doc.setFontSize(8);
  doc.text(
    "A certificate of appreciation for donations confirmed by the hospital or camp. It is not a medical record.",
    cx,
    190,
    { align: "center" }
  );

  const fileName = `Blood-Donor-Certificate-${badge.title.replace(/[^a-z0-9]+/gi, "-")}.pdf`;
  doc.save(fileName);
}

export default function CertificatePage() {
  const { donor } = useOutletContext();
  const { key } = useParams();
  const [badge, setBadge] = useState(null);
  const [status, setStatus] = useState("loading"); // loading | ready | error

  useEffect(() => {
    let cancelled = false;
    fetchBadges()
      .then((data) => {
        if (cancelled) return;
        setBadge(data.badges.find((b) => b.key === key) || null);
        setStatus("ready");
      })
      .catch(() => {
        if (!cancelled) setStatus("error");
      });
    return () => {
      cancelled = true;
    };
  }, [key]);

  if (status === "loading") return <p>Loading your certificate...</p>;

  if (status === "error") {
    return (
      <p className="notice notice--warn">
        Your certificate could not be loaded right now. <Link to="/donor/badges" className="link">Back to badges</Link>
      </p>
    );
  }

  if (!badge || !badge.earned) {
    return (
      <p className="notice notice--warn">
        This badge has not been earned yet, so there is no certificate. <Link to="/donor/badges" className="link">Back to badges</Link>
      </p>
    );
  }

  const dateText = badge.earnedOn ? formatDate(badge.earnedOn) : "-";
  const refNo = referenceNumber(donor.fullName, badge.key, badge.earnedOn);

  return (
    <>
      <div className="cert-actions">
        <Link to="/donor/badges" className="link">Back to badges</Link>
        <button
          type="button"
          className="bp-btn"
          onClick={() => downloadPdf({ name: donor.fullName, badge, dateText, refNo })}
        >
          Download PDF
        </button>
      </div>

      <div className="cert-sheet">
        <div className="cert">
          <div className="cert__inner">
            <p className="cert__brand">Blood Donor Finder</p>
            <h1 className="cert__title">Certificate of Appreciation</h1>
            <p className="cert__small">This certificate is proudly presented to</p>
            <p className="cert__name">{donor.fullName}</p>
            <p className="cert__text">
              in sincere appreciation of {milestoneText(badge.threshold)} Thank you for giving your time
              and care to help others.
            </p>
            <p className="cert__badge">{badge.title}</p>

            <div className="cert__foot">
              <div>
                <strong>{dateText}</strong>
                <span>Date earned</span>
              </div>
              <div>
                <strong>{refNo}</strong>
                <span>Certificate number</span>
              </div>
            </div>

            <p className="cert__note">
              A certificate of appreciation for donations confirmed by the hospital or camp. It is not a medical record.
            </p>
          </div>
        </div>
      </div>
    </>
  );
}