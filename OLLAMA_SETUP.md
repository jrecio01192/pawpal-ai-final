# PawPal+ — Free Local AI Setup

**No paid API key required.** Tested code path uses the Ollama local API. The model itself must be installed and manually tested on the user's PC.

1. Install Ollama for Windows: https://ollama.com/download/windows
2. Open the Ollama application on your PC.
3. In VS Code Terminal (PowerShell or CMD):

   ```powershell
   ollama pull gemma3:1b
   ollama list
   ```

4. Launch your app from the `pawpal-ai-final` project folder:

   ```powershell
   py -m pip install -r requirements.txt
   py -m pytest -q
   py -m streamlit run app.py
   ```

5. In Streamlit, **Pets**: add a pet; **Tasks**: add an unfinished feeding task scheduled earlier today.
6. **AI Planner**: select **Local AI — Ollama (free, no API key)**, leave model `gemma3:1b`, then click **Generate daily care plan**.
7. Success: **Result: AI (local Ollama)**. You should see grounded recommendations for your existing task(s).
8. If the result is **Rules-only preview** with a warning, the model did not produce valid/available output. Check that the Ollama app is running, `ollama list` shows `gemma3:1b`, and that local port 11434 is available. Try again; a somewhat larger model such as `gemma3:4b` may give more reliable JSON on capable computers.

**Presentation demonstration:** Create an overdue feeding task and two tasks with identical times, generate a local AI plan, show **Result: AI (local Ollama)**, explain why the validator checks task IDs and priorities, mark a task complete, and regenerate the plan.

**Important limitations:** The app does not automatically perform actions; users review recommendations and manually update tasks. It is a human-in-the-loop planning workflow, not an autonomous medical advisor. Records are stored in Streamlit session memory, not a database. The automated tests mock the local API: run the model locally yourself before claiming live AI behavior in your presentation.

**Security:** Ollama integration uses only `http://127.0.0.1:11434/api/chat` for local requests. The optional OpenAI mode remains in the app but is not necessary. Never upload API keys or medical records to GitHub.
