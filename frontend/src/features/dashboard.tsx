import { Button } from "../components/ui/button";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, BookOpen, Layers3, Magnet } from "lucide-react";
import { Link } from "react-router";
import { progressOptions, sessionOptions } from "../app/queries";
import desk from "../assets/study-desk.webp";
import { EmptyState, ErrorState, Loading } from "../components/feedback";
import { RecentActivity, StatusDistribution } from "./progress";

export function Dashboard() {
  const progress = useQuery(progressOptions);
  const user = useQuery(sessionOptions);
  const name = user.data?.fullname.trim().split(/\s+/u)[0];
  const selected = progress.data?.units.filter((unit) => unit.selected) ?? [];
  const active = progress.data && progress.data.total > 0;
  return (
    <>
      <header className="page-heading">
        <h1>
          {name ? (
            <>
              Welcome, <bdi>{name}</bdi>
            </>
          ) : (
            "Overview"
          )}
        </h1>
        <p>Your English vocabulary and learning progress.</p>
      </header>
      <section className="dashboard-hero">
        <div className="hero-content">
          <h2>Your study desk</h2>
          <p>
            {active
              ? `${progress.data.total.toLocaleString("en")} words in your Magnets. Start a session to practice.`
              : progress.data
                ? "Choose a unit to add your first words and start studying."
                : "Practice vocabulary from your selected units."}
          </p>
          <Button asChild>
            <Link to={active || !progress.data ? "/study" : "/books"}>
              {active || !progress.data ? "Start studying" : "Browse books"}{" "}
              <ArrowRight size={18} aria-hidden />
            </Link>
          </Button>
        </div>
        <img
          src={desk}
          alt=""
          width="800"
          height="534"
          className="hero-image"
        />
      </section>
      {progress.isPending && <Loading label="Loading your overview" />}
      {progress.isError && (
        <ErrorState
          error={progress.error}
          retry={() => void progress.refetch()}
        />
      )}
      {progress.data && (
        <>
          <section className="section-gap" aria-labelledby="magnet-heading">
            <div className="section-heading">
              <h2 id="magnet-heading">
                <Magnet size={21} aria-hidden /> Your Magnets
              </h2>
              <Link to="/vocabulary">
                View vocabulary <ArrowRight size={15} aria-hidden />
              </Link>
            </div>
            <StatusDistribution progress={progress.data} />
          </section>
          <div className="dashboard-columns">
            <section
              className="panel shelf-panel"
              aria-labelledby="units-heading"
            >
              <div className="section-heading">
                <h2 id="units-heading">
                  <BookOpen size={21} aria-hidden /> Selected units
                </h2>
                <Link to="/books">
                  Browse <ArrowRight size={15} aria-hidden />
                </Link>
              </div>
              {selected.length === 0 ? (
                <EmptyState title="No units selected">
                  <p>Choose a unit from the library.</p>
                </EmptyState>
              ) : (
                <ul className="shelf-list">
                  {selected.slice(0, 6).map((unit) => (
                    <li key={`${unit.book_id}-${unit.unit_id}`}>
                      <Link to={`/books/${unit.book_id}`}>
                        <span>
                          Book {unit.book_id} · Unit {unit.unit_id}
                        </span>
                        <span>{unit.selected_count} words</span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </section>
            <section
              className="panel activity-panel"
              aria-labelledby="activity-heading"
            >
              <div className="section-heading">
                <h2 id="activity-heading">
                  <Layers3 size={21} aria-hidden /> Recent activity
                </h2>
                <Link to="/progress">
                  Progress <ArrowRight size={15} aria-hidden />
                </Link>
              </div>
              <RecentActivity progress={progress.data} />
            </section>
          </div>
        </>
      )}
    </>
  );
}
