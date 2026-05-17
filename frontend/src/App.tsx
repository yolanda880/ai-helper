import LeftPanel from "./components/LeftPanel";
import ChatPanel from "./components/ChatPanel";
import RightPanel from "./components/RightPanel";

export default function App() {
  return (
    <div className="flex h-full w-full">
      <LeftPanel />
      <ChatPanel />
      <RightPanel />
    </div>
  );
}
