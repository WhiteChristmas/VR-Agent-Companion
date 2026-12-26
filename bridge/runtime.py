"""One runtime per PC. Models are shared, conversations and VAD are per socket."""
import os

from agent import AgentSession
from jobs import CodexJobs
from brain import Brain
from memory import Memory
from proactive import ProactivePolicy
from task_journal import TaskJournal
from setup_models import FILES, ROOT, valid
from speech import Recognizer, Speaker
from workspace_tools import execute_tool, tool_declarations


MAX_MESSAGE_BYTES = 4 * 1024 * 1024


def load_recognizer():
    try:
        # Validate before entering native model loaders, which can abort on bad files.
        if all(valid(ROOT / name, digest) for name, (_, digest) in FILES.items()):
            return Recognizer()
        print("ASR unavailable. Run uv run python setup_models.py in bridge.", flush=True)
    except Exception as exc:
        print(f"ASR unavailable ({type(exc).__name__})", flush=True)
    return None


class AgentRuntime:
    def __init__(self, workspace, db, client, system, *, local_only=False):
        self.workspace = workspace
        self.jobs = CodexJobs()
        self.memory = Memory(db, workspace)
        self.journal = TaskJournal(db, workspace)
        self.proactive = ProactivePolicy(db, workspace)
        self.brain = None
        if not local_only and (client or os.getenv("NAIWA_LLM_URL", "").strip()):
            self.brain = Brain(client, system, tool_declarations())
        self.speaker = Speaker(None if local_only else client)
        self.recognizer = load_recognizer()

    def description(self):
        asr = "SenseVoice" if self.recognizer else "text only"
        model = self.brain.model if self.brain else "local commands"
        return f"VR Agent Companion: ASR={asr}, LLM={model}, TTS={self.speaker.provider}"

    def session(self, ws):
        return AgentSession(ws, self.workspace, self.brain, self.speaker,
                            self.recognizer, self.memory, execute_tool, self.jobs,
                            journal=self.journal, proactive=self.proactive)
