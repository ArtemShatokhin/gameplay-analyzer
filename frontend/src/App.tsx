import { Sidebar } from "./components/Sidebar";
import { CostsPage } from "./pages/CostsPage";
import { GamePage } from "./pages/GamePage";
import { GamesPage } from "./pages/GamesPage";
import { RunPage } from "./pages/RunPage";
import { useRoute } from "./router";

export function App() {
  const route = useRoute();
  return (
    <div className="shell">
      <Sidebar route={route} />
      <main>
        {route.page === "run" ? (
          <RunPage key={route.jobId} jobId={route.jobId} tab={route.tab} role={route.role} />
        ) : route.page === "costs" ? (
          <CostsPage />
        ) : route.page === "game" ? (
          <GamePage key={route.gameId} gameId={route.gameId} />
        ) : (
          <GamesPage q={route.q} />
        )}
      </main>
    </div>
  );
}
