import {
  Instagram,
  Youtube,
  Facebook,
  Linkedin,
  Megaphone,
  Network,
  Calculator,
} from "lucide-react";
export function Platforms() {
  return (
    <section
      id="integrations"
      className="integrations reveal"
      aria-label="Supported platform integrations"
    >
      <div className="wrap block-section">
        <h2>Supported Platforms</h2>
        <div className="grid-four">
          <span>
            <Instagram size={28} strokeWidth={2.4} />
            Instagram
          </span>
          <span>
            <Youtube size={34} strokeWidth={2.5} />
            YouTube
          </span>
          <span>
            <svg width="25" height="27" viewBox="0 0 24 26" fill="currentColor" aria-hidden>
              <path d="M14 1h4c.3 3 2 5 5.5 5.3v4.2c-2 0-4-1-5.5-2v8.6a8 8 0 1 1-8.9-8V14a3.6 3.6 0 1 0 4.9 3.3Z" />
            </svg>
            TikTok
          </span>
          <span>
            <Facebook size={26} fill="currentColor" strokeWidth={1.5} />
            Facebook
          </span>
          <span>
            <Linkedin size={26} strokeWidth={2.5} /> LinkedIn
          </span>
          <span>
            <Megaphone /> Meta Ad Library
          </span>
          <span>
            <Calculator /> OR-Tools ILP
          </span>
          <span>
            <Network /> Neo4j Graph
          </span>
        </div>
      </div>
    </section>
  );
}
