# CrewAI Workflow Manager

A professional Gradio-based UI for managing CrewAI configurations.

## Features

- **Agent Management**: Configure agent role, goal, and backstory
- **Task Management**: Define task descriptions and expected outputs
- **Tools Management**: (Coming soon) Configure custom tools

## Usage

1. Install dependencies:
```bash
pip install gradio pyyaml
```

2. Run the application:
```bash
python ManageWorkflow/app.py
```

3. Open your browser at: http://127.0.0.1:7860

## Interface

- **Agent Tab**: Edit and save agent configurations to `config/agents.yaml`
- **Tasks Tab**: Edit and save task configurations to `config/tasks.yaml`
- **Tools Tab**: Placeholder for future tool configuration

All changes are saved directly to the YAML configuration files.
