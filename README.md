# CrewAI Tutorial - Email Drafting Crew

A CrewAI-powered application that transforms casual email drafts into professional, well-formatted emails using AI agents.

## Features

- ✉️ Professional email drafting and refinement
- 🤖 AI-powered email assistant using CrewAI framework
- 💾 Long-term memory for context retention
- 🔧 Configurable agents and tasks via YAML files

## Prerequisites

- Python 3.10 or higher
- OpenAI API key

## Installation

1. **Clone the repository**
   ```bash
   git clone <your-repo-url>
   cd crewai-tutorial
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv .venv
   ```

3. **Activate the virtual environment**
   - Windows (PowerShell):
     ```powershell
     .\.venv\Scripts\Activate.ps1
     ```
   - Windows (Command Prompt):
     ```cmd
     .venv\Scripts\activate.bat
     ```
   - macOS/Linux:
     ```bash
     source .venv/bin/activate
     ```

4. **Install dependencies**
   ```bash
   pip install crewai crewai-tools python-dotenv pyyaml openai
   ```

5. **Set up environment variables**
   
   Create a `.env` file in the root directory:
   ```env
   OPENAI_API_KEY=your_openai_api_key_here
   ```

## Configuration

The project uses YAML configuration files for agents and tasks:

- `config/agents.yaml` - Agent configurations
- `config/tasks.yaml` - Task definitions

## Usage

### Run the main email drafting application

```bash
python main.py
```

This will transform a casual email into a professional format using the AI agent.

### Access Long-Term Memory

View stored memories:
```bash
python mem.py
```

Query the memory database directly:
```bash
python sql.py
```

### Test Storage Paths

Check CrewAI storage locations:
```bash
python test.py
```

## Project Structure

```
crewai-tutorial/
├── config/
│   ├── agents.yaml          # Agent configurations
│   └── tasks.yaml           # Task definitions
├── ManageWorkflow/          # Advanced workflow management
│   ├── app.py
│   ├── app_backup.py
│   ├── README.md
│   └── config/             # Additional configs
├── main.py                  # Main application
├── mem.py                   # Memory access examples
├── sql.py                   # Direct database queries
├── test.py                  # Storage path utilities
├── .env                     # Environment variables (create this)
├── .gitignore              # Git ignore rules
└── README.md               # This file
```

## How It Works

1. **Load Configuration**: Reads agent and task configs from YAML files
2. **Initialize Crew**: Creates an email assistant agent with memory enabled
3. **Process Input**: Takes casual email text as input
4. **AI Processing**: The agent refines and professionalizes the email
5. **Store Memory**: Automatically stores context in long-term memory
6. **Return Result**: Outputs the professionally formatted email

## Memory System

CrewAI stores data in:
- **Long-term memory**: `C:\Users\<username>\AppData\Local\CrewAI\crewai-tutorial\long_term_memory_storage.db`
- **Short-term memory**: Session-specific, cleared between runs
- **Task outputs**: `latest_kickoff_task_outputs.db`

## Troubleshooting

### Virtual Environment Issues
If you get execution policy errors on Windows:
```powershell
Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

### Missing Dependencies
Reinstall all dependencies:
```bash
pip install --upgrade crewai crewai-tools python-dotenv pyyaml openai
```

### API Key Issues
Ensure your `.env` file exists and contains a valid OpenAI API key.

## Contributing

Feel free to submit issues or pull requests for improvements.

## License

MIT License
