import gradio as gr
import yaml
import os
from pathlib import Path
from typing import Dict, List, Any, Tuple
import sys
from io import StringIO
from contextlib import redirect_stdout, redirect_stderr
import threading

# Get the root directory (parent of ManageWorkflow)
ROOT_DIR = Path(__file__).parent.parent
CONFIG_DIR = Path(__file__).parent / "config"

# Add root directory to Python path to import main.py
sys.path.insert(0, str(ROOT_DIR))

# Master library files (managed via UI)
AVAILABLE_AGENTS_FILE = CONFIG_DIR / "available_agents.yaml"
AVAILABLE_TASKS_FILE = CONFIG_DIR / "available_tasks.yaml"
CREWS_FILE = CONFIG_DIR / "crews.yaml"

# Runtime files (auto-generated for crew execution)
AGENTS_FILE = ROOT_DIR / "config" / "agents.yaml"
TASKS_FILE = ROOT_DIR / "config" / "tasks.yaml"

AGENT_ATTRS_FILE = CONFIG_DIR / "agent_attributes.yaml"
TASK_ATTRS_FILE = CONFIG_DIR / "task_attributes.yaml"
TOOL_ATTRS_FILE = CONFIG_DIR / "tool_attributes.yaml"
CREW_ATTRS_FILE = CONFIG_DIR / "crew_attributes.yaml"


def load_yaml(file_path):
    """Load YAML file and return its contents."""
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)


def save_yaml(file_path, data):
    """Save data to YAML file."""
    with open(file_path, 'w') as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False)


def load_attributes(attr_file_path):
    """Load attribute definitions from YAML file."""
    config = load_yaml(attr_file_path)
    return config.get('attributes', [])


def get_entity_list(config_file):
    """Get list of all entities in a config file."""
    try:
        config = load_yaml(config_file)
        if config:
            entities = list(config.keys())
            print(f"Loaded {len(entities)} entities from {config_file.name}: {entities}")
            return entities
        print(f"No entities found in {config_file.name}")
        return []
    except Exception as e:
        print(f"Error loading entity list from {config_file.name}: {e}")
        return []


def load_config_values(config_file, entity_name, attributes):
    """Load configuration values for all attributes."""
    try:
        config = load_yaml(config_file)
        entity = config.get(entity_name, {})
    except Exception as e:
        print(f"Error loading config: {e}")
        entity = {}
    
    values = []
    for attr in attributes:
        attr_name = attr['name']
        attr_type = attr['type']
        
        value = entity.get(attr_name, '')
        
        # Handle different types
        if attr_type == 'checkbox':
            values.append(bool(value) if value != '' else False)
        elif attr_type == 'number':
            values.append(value if value != '' else None)
        else:
            # Clean up string values (strip extra whitespace)
            if value:
                values.append(str(value).strip())
            else:
                values.append('')
    
    return values


def save_config_values(config_file, entity_name, attributes, *values):
    """Save configuration values for all attributes."""
    if not entity_name or not entity_name.strip():
        return "❌ Error: Entity name cannot be empty!"
    
    entity_config = {}
    
    for attr, value in zip(attributes, values):
        attr_name = attr['name']
        attr_type = attr['type']
        
        # Only save non-empty values
        if attr_type == 'checkbox':
            if value:  # Only save if True
                entity_config[attr_name] = value
        elif attr_type == 'number':
            if value is not None and value != '':
                entity_config[attr_name] = int(value) if isinstance(value, (int, float)) else value
        else:
            if value and value.strip():  # Only save non-empty strings
                entity_config[attr_name] = value.strip()
    
    # Load existing config and update
    try:
        config = load_yaml(config_file)
    except:
        config = {}
    
    config[entity_name.strip()] = entity_config
    save_yaml(config_file, config)
    return f"✅ Configuration saved successfully: {entity_name}"


def delete_entity(config_file, entity_name):
    """Delete an entity from the config file."""
    try:
        config = load_yaml(config_file)
        if entity_name in config:
            del config[entity_name]
            save_yaml(config_file, config)
            return f"✅ Deleted: {entity_name}", get_entity_list(config_file)
        return f"❌ Entity not found: {entity_name}", get_entity_list(config_file)
    except Exception as e:
        return f"❌ Error: {str(e)}", get_entity_list(config_file)


def run_crew_from_config(crew_name, input_text, progress=gr.Progress()):
    """Run a crew based on configuration with streaming output."""
    if not crew_name or not crew_name.strip():
        yield "❌ Please select a crew", ""
        return
    
    if not input_text or not input_text.strip():
        yield "❌ Please provide input text", ""
        return
    
    try:
        progress(0, desc="Loading configuration...")
        yield "", "🔄 Loading crew configuration...\n"
        
        from crewai import Agent, Task, Crew
        from langchain_openai import ChatOpenAI
        from dotenv import load_dotenv
        import time
        load_dotenv()
        
        # Load configurations from master library
        crews_config = load_yaml(CREWS_FILE)
        available_agents_config = load_yaml(AVAILABLE_AGENTS_FILE)
        available_tasks_config = load_yaml(AVAILABLE_TASKS_FILE)
        
        crew_def = crews_config.get(crew_name)
        if not crew_def:
            yield f"❌ Crew '{crew_name}' not found", ""
            return
        
        progress(0.2, desc="Preparing runtime configuration...")
        verbose_log = "🔄 Loading crew configuration...\n✅ Crew configuration loaded\n\n📋 Extracting required agents and tasks...\n"
        yield "", verbose_log
        
        # Parse task assignments to determine which agents are needed
        task_agent_map = {}
        task_agents_str = crew_def.get('task_agents', '')
        
        if task_agents_str and task_agents_str.strip():
            for assignment in task_agents_str.split('\n'):
                if ':' in assignment and assignment.strip():
                    task_name, agent_name = assignment.strip().split(':', 1)
                    task_agent_map[task_name.strip()] = agent_name.strip()
        
        # Get list of tasks needed for this crew
        task_names = [t.strip() for t in crew_def.get('tasks', '').split('\n') if t.strip()]
        
        # Validate that all tasks have agents assigned
        verbose_log += f"  → Found {len(task_names)} task(s) in crew\n"
        verbose_log += f"  → Found {len(task_agent_map)} task-agent assignment(s)\n"
        yield "", verbose_log
        
        missing_agents = []
        for task_name in task_names:
            if task_name not in task_agent_map:
                missing_agents.append(task_name)
        
        if missing_agents:
            error_msg = f"❌ ERROR: The following tasks don't have agents assigned:\n"
            for task in missing_agents:
                error_msg += f"  • {task}\n"
            error_msg += "\nPlease edit the crew configuration and assign an agent to each task."
            yield error_msg, verbose_log + "\n" + error_msg
            return
        
        # Determine which agents are actually needed
        needed_agents = set()
        for task_name in task_names:
            agent_name = task_agent_map.get(task_name)
            if agent_name:
                needed_agents.add(agent_name)
        
        # Extract only needed agents from available agents
        runtime_agents_config = {}
        for agent_name in needed_agents:
            if agent_name in available_agents_config:
                runtime_agents_config[agent_name] = available_agents_config[agent_name]
                verbose_log += f"  ✓ Extracted agent: {agent_name}\n"
                yield "", verbose_log
        
        # Extract only needed tasks from available tasks
        runtime_tasks_config = {}
        for task_name in task_names:
            if task_name in available_tasks_config:
                runtime_tasks_config[task_name] = available_tasks_config[task_name]
                verbose_log += f"  ✓ Extracted task: {task_name}\n"
                yield "", verbose_log
        
        # Write runtime configuration files
        verbose_log += "\n💾 Writing runtime configuration files...\n"
        yield "", verbose_log
        
        save_yaml(AGENTS_FILE, runtime_agents_config)
        verbose_log += "  ✓ Wrote agents.yaml with {} agent(s)\n".format(len(runtime_agents_config))
        yield "", verbose_log
        
        save_yaml(TASKS_FILE, runtime_tasks_config)
        verbose_log += "  ✓ Wrote tasks.yaml with {} task(s)\n".format(len(runtime_tasks_config))
        yield "", verbose_log
        
        progress(0.4, desc="Creating agents and tasks...")
        verbose_log += "\n🤖 Instantiating agents...\n"
        yield "", verbose_log
        
        # Create only the needed agents
        created_agents = {}
        for agent_name, agent_config in runtime_agents_config.items():
            llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.7)
            created_agents[agent_name] = Agent(
                role=agent_config.get('role', ''),
                goal=agent_config.get('goal', ''),
                backstory=agent_config.get('backstory', ''),
                verbose=agent_config.get('verbose', True),
                llm=llm
            )
            verbose_log += f"  ✓ Created agent: {agent_name}\n"
            yield "", verbose_log
        
        # Create tasks with their assigned agents
        verbose_log += "\n📝 Creating tasks...\n"
        yield "", verbose_log
        
        # Parse input - try JSON first, fall back to plain text
        import json
        input_variables = {}
        try:
            # Try to parse as JSON
            input_variables = json.loads(input_text)
            verbose_log += f"  ✓ Parsed JSON input with {len(input_variables)} key(s)\n"
            yield "", verbose_log
        except (json.JSONDecodeError, TypeError):
            # Fall back to plain text - create default structure
            input_variables = {
                'input': input_text,
                'text': input_text,
                'content': input_text
            }
            verbose_log += "  ✓ Using plain text input\n"
            yield "", verbose_log
        
        created_tasks = []
        for task_name in task_names:
            task_config = runtime_tasks_config.get(task_name)
            if not task_config:
                continue
            
            agent_name = task_agent_map.get(task_name)
            if not agent_name or agent_name not in created_agents:
                continue
            
            # Replace variables in description
            description = task_config.get('description', '')
            try:
                description = description.format(**input_variables)
            except KeyError as e:
                verbose_log += f"  ⚠️ Warning: Task {task_name} missing variable {e}\n"
                yield "", verbose_log
            
            task = Task(
                description=description,
                expected_output=task_config.get('expected_output', ''),
                agent=created_agents[agent_name]
            )
            created_tasks.append(task)
            verbose_log += f"  ✓ Created task: {task_name} → {agent_name}\n"
            yield "", verbose_log
        
        if not created_tasks:
            yield "❌ No valid tasks configured", verbose_log
            return
        
        progress(0.5, desc="Building crew...")
        verbose_log += "\n🔧 Building crew...\n"
        verbose_log += f"  → {len(created_agents)} agent(s)\n"
        verbose_log += f"  → {len(created_tasks)} task(s)\n"
        verbose_log += f"  → Process: {crew_def.get('process', 'sequential')}\n"
        yield "", verbose_log
        
        # Create crew with only the needed agents
        crew = Crew(
            agents=list(created_agents.values()),
            tasks=created_tasks,
            process=crew_def.get('process', 'sequential'),
            verbose=crew_def.get('verbose', True)
        )
        
        progress(0.6, desc="Running crew...")
        verbose_log += "✅ Crew built successfully\n\n🚀 Starting crew execution...\n" + "="*60 + "\n\n"
        yield "", verbose_log
        
        # Capture output with streaming
        output_buffer = StringIO()
        
        # Run crew in a way that captures output
        class StreamCapture:
            def __init__(self, original_stream, callback):
                self.original_stream = original_stream
                self.callback = callback
                self.buffer = ""
            
            def write(self, text):
                self.original_stream.write(text)
                self.buffer += text
                self.callback(self.buffer)
            
            def flush(self):
                self.original_stream.flush()
        
        accumulated_output = verbose_log
        
        def update_output(new_text):
            nonlocal accumulated_output
            accumulated_output = verbose_log + new_text
        
        import sys
        old_stdout = sys.stdout
        old_stderr = sys.stderr
        
        try:
            # Use threading to run crew and capture output
            result_container = []
            exception_container = []
            
            def run_crew_thread():
                try:
                    sys.stdout = StreamCapture(old_stdout, update_output)
                    sys.stderr = StreamCapture(old_stderr, update_output)
                    result = crew.kickoff()
                    result_container.append(result)
                except Exception as e:
                    exception_container.append(e)
                finally:
                    sys.stdout = old_stdout
                    sys.stderr = old_stderr
            
            crew_thread = threading.Thread(target=run_crew_thread)
            crew_thread.start()
            
            # Stream output while crew is running
            last_output = ""
            while crew_thread.is_alive():
                current_output = accumulated_output
                if current_output != last_output:
                    yield "", current_output
                    last_output = current_output
                time.sleep(0.3)  # Update every 300ms
            
            crew_thread.join()
            
            # Final update
            yield "", accumulated_output
            
            if exception_container:
                raise exception_container[0]
            
            progress(1.0, desc="Complete!")
            
            final_result = str(result_container[0]) if result_container else "No result"
            final_log = accumulated_output + "\n" + "="*60 + "\n\n✅ EXECUTION COMPLETE!\n"
            
            yield final_result, final_log
            
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
        
    except Exception as e:
        import traceback
        error_msg = f"❌ Error running crew: {str(e)}"
        error_trace = traceback.format_exc()
        yield error_msg, error_trace


# Custom CSS for professional look
custom_css = """
.gradio-container {
    font-family: 'Inter', sans-serif;
}

.tab-nav button {
    font-size: 16px;
    font-weight: 500;
    padding: 12px 24px;
}

h1 {
    color: #1e293b;
    font-weight: 700;
    margin-bottom: 0.5rem;
}

.section-header {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 16px 20px;
    border-radius: 8px;
    margin-bottom: 20px;
    font-size: 18px;
    font-weight: 600;
}

.info-box {
    background-color: #f0f9ff;
    border-left: 4px solid #3b82f6;
    padding: 16px;
    border-radius: 4px;
    margin-bottom: 20px;
}
"""

# Load attribute definitions
agent_attributes = load_attributes(AGENT_ATTRS_FILE)
task_attributes = load_attributes(TASK_ATTRS_FILE)
tool_attributes = load_attributes(TOOL_ATTRS_FILE)
crew_attributes = load_attributes(CREW_ATTRS_FILE)

# Get available tasks and agents for crews tab (from master library)
available_tasks = get_entity_list(AVAILABLE_TASKS_FILE)
available_agents = get_entity_list(AVAILABLE_AGENTS_FILE)

# Build the Gradio interface
with gr.Blocks() as app:
    gr.Markdown(
        """
        # 🚀 CrewAI Workflow Manager
        ### Configure your AI agents, tasks, and crews
        """
    )
    
    with gr.Tabs() as tabs:
        # ============= AGENTS TAB =============
        with gr.Tab("👤 Agents", id=0):
            gr.Markdown('<div class="section-header">📋 Agent Configuration</div>')
            
            with gr.Row():
                # Left sidebar for entity listVAILABLE_A
                with gr.Column(scale=1, min_width=250):
                    gr.Markdown("### 📋 Agents")
                    agent_list = gr.Radio(
                        choices=get_entity_list(AGENTS_FILE),
                        label="Select Agent",
                        interactive=True
                    )
                    
                    agent_refresh_btn = gr.Button("🔄 Refresh List", size="sm", variant="secondary")
                    
                    with gr.Row():
                        agent_new_btn = gr.Button("➕ New", size="sm", variant="secondary")
                        agent_delete_btn = gr.Button("🗑️ Delete", size="sm", variant="stop")
                    
                    agent_name_input = gr.Textbox(
                        label="Agent Name",
                        placeholder="e.g., email_assistant",
                        visible=False
                    )
                    agent_name_confirm = gr.Button("✅ Create", visible=False, variant="primary", size="sm")
                    agent_list_status = gr.Textbox(label="", show_label=False, interactive=False, container=False)
                
                # Right side for configuration
                with gr.Column(scale=3):
                    gr.Markdown(
                        '<div class="info-box">💡 <strong>Tip:</strong> Select an agent from the list or create a new one. Only non-empty values will be saved.</div>'
                    )
                    
                    agent_current_name = gr.Textbox(
                        label="📝 Current Agent Name",
                        interactive=False,
                        value=""
                    )
                    
                    agent_inputs = []
                    
                    # Dynamically create input fields
                    for attr in agent_attributes:
                        emoji_map = {
                            'role': '🎭', 'goal': '🎯', 'backstory': '📖',
                            'verbose': '🔊', 'allow_delegation': '👥',
                            'max_iter': '🔄', 'max_rpm': '⚡', 'memory': '🧠'
                        }
                        
                        label = f"{emoji_map.get(attr['name'], '📌')} {attr['name'].replace('_', ' ').title()}"
                        
                        if attr['type'] == 'checkbox':
                            input_field = gr.Checkbox(label=label, info=attr['description'])
                        elif attr['type'] == 'number':
                            input_field = gr.Number(label=label, info=attr['description'])
                        else:
                            input_field = gr.Textbox(label=label, lines=attr.get('lines', 2), info=attr['description'])
                        
                        agent_inputs.append(input_field)
                    
                    agent_save_btn = gr.Button("💾 Save Configuration", variant="primary", size="lg")
                    agent_status = gr.Textbox(label="", interactive=False, show_label=False, container=False)
            
            # Event handlers
            def load_selected_agent(agent_name):
                if agent_name:
                    values = load_config_values(AVAILABLE_AGENTS_FILE, agent_name, agent_attributes)
                    return [agent_name] + values
                return [""] + [None] * len(agent_inputs)
            
            agent_list.change(fn=load_selected_agent, inputs=[agent_list], outputs=[agent_current_name] + agent_inputs)
            
            agent_new_btn.click(
                fn=lambda: [gr.update(visible=True), gr.update(visible=True), ""],
                outputs=[agent_name_input, agent_name_confirm, agent_name_input]
            )
            
            def create_new_agent(name):
                if name and name.strip():
                    entities = get_entity_list(AVAILABLE_AGENTS_FILE)
                    if name.strip() in entities:
                        return [gr.update(visible=False), gr.update(visible=False), f"❌ Agent '{name}' already exists!",
                                gr.update(choices=entities, value=None), ""] + [None] * len(agent_inputs)
                    return [gr.update(visible=False), gr.update(visible=False), f"✅ Ready to configure: {name}",
                            gr.update(choices=entities + [name.strip()], value=name.strip()), name.strip()] + [None] * len(agent_inputs)
                return [gr.update(), gr.update(), "❌ Name cannot be empty!", gr.update(), ""] + [None] * len(agent_inputs)
            
            agent_name_confirm.click(fn=create_new_agent, inputs=[agent_name_input],
                                    outputs=[agent_name_input, agent_name_confirm, agent_list_status, agent_list, agent_current_name] + agent_inputs)
            
            def delete_agent_handler(agent_name):
                if agent_name:
                    status, entities = delete_entity(AVAILABLE_AGENTS_FILE, agent_name)
                    return [status, gr.update(choices=entities, value=None), ""] + [None] * len(agent_inputs)
                return ["❌ No agent selected!", gr.update(), ""] + [None] * len(agent_inputs)
            
            agent_delete_btn.click(fn=delete_agent_handler, inputs=[agent_list],
                                  outputs=[agent_list_status, agent_list, agent_current_name] + agent_inputs)
            
            def save_agent_handler(current_name, *values):
                if not current_name:
                    return "❌ No agent selected!", gr.update()
                status = save_config_values(AVAILABLE_AGENTS_FILE, current_name, agent_attributes, *values)
                return status, gr.update(choices=get_entity_list(AVAILABLE_AGENTS_FILE), value=current_name)
            
            agent_save_btn.click(fn=save_agent_handler, inputs=[agent_current_name] + agent_inputs,
                                outputs=[agent_status, agent_list])
            
            # Refresh agents list
            def refresh_agents():
                entities = get_entity_list(AVAILABLE_AGENTS_FILE)
                return gr.update(choices=entities, value=None)
            
            agent_refresh_btn.click(fn=refresh_agents, outputs=agent_list)
        
        # ============= TASKS TAB =============
        with gr.Tab("✅ Tasks", id=1):
            gr.Markdown('<div class="section-header">📝 Task Configuration</div>')
            
            with gr.Row():
                # Left sidebarAVAILABLE_
                with gr.Column(scale=1, min_width=250):
                    gr.Markdown("### 📋 Tasks")
                    task_list = gr.Radio(choices=get_entity_list(TASKS_FILE), label="Select Task", interactive=True)
                    
                    task_refresh_btn = gr.Button("🔄 Refresh List", size="sm", variant="secondary")
                    
                    with gr.Row():
                        task_new_btn = gr.Button("➕ New", size="sm", variant="secondary")
                        task_delete_btn = gr.Button("🗑️ Delete", size="sm", variant="stop")
                    
                    task_name_input = gr.Textbox(label="Task Name", placeholder="e.g., email_task", visible=False)
                    task_name_confirm = gr.Button("✅ Create", visible=False, variant="primary", size="sm")
                    task_list_status = gr.Textbox(label="", show_label=False, interactive=False, container=False)
                
                # Right side
                with gr.Column(scale=3):
                    gr.Markdown('<div class="info-box">💡 <strong>Tip:</strong> Select a task or create new. Use {variable_name} for dynamic inputs.</div>')
                    
                    task_current_name = gr.Textbox(label="📝 Current Task Name", interactive=False, value="")
                    
                    task_inputs = []
                    for attr in task_attributes:
                        emoji_map = {
                            'description': '📄', 'expected_output': '🎁', 'context': '📚',
                            'async_execution': '⚡', 'output_file': '💾',
                            'output_json': '📊', 'output_pydantic': '🔧', 'human_input': '👤'
                        }
                        
                        label = f"{emoji_map.get(attr['name'], '📌')} {attr['name'].replace('_', ' ').title()}"
                        
                        if attr['type'] == 'checkbox':
                            input_field = gr.Checkbox(label=label, info=attr['description'])
                        elif attr['type'] == 'number':
                            input_field = gr.Number(label=label, info=attr['description'])
                        else:
                            input_field = gr.Textbox(label=label, lines=attr.get('lines', 2), info=attr['description'])
                        
                        task_inputs.append(input_field)
                    
                    task_save_btn = gr.Button("💾 Save Configuration", variant="primary", size="lg")
                    task_status = gr.Textbox(label="", interactive=False, show_label=False, container=False)
            
            # Event handlers
            def load_selected_task(task_name):
                if task_name:
                    values = load_config_values(AVAILABLE_TASKS_FILE, task_name, task_attributes)
                    return [task_name] + values
                return [""] + [None] * len(task_inputs)
            
            task_list.change(fn=load_selected_task, inputs=[task_list], outputs=[task_current_name] + task_inputs)
            
            task_new_btn.click(fn=lambda: [gr.update(visible=True), gr.update(visible=True), ""],
                              outputs=[task_name_input, task_name_confirm, task_name_input])
            
            def create_new_task(name):
                if name and name.strip():
                    entities = get_entity_list(AVAILABLE_TASKS_FILE)
                    if name.strip() in entities:
                        return [gr.update(visible=False), gr.update(visible=False), f"❌ Task '{name}' exists!",
                                gr.update(choices=entities, value=None), ""] + [None] * len(task_inputs)
                    return [gr.update(visible=False), gr.update(visible=False), f"✅ Ready to configure: {name}",
                            gr.update(choices=entities + [name.strip()], value=name.strip()), name.strip()] + [None] * len(task_inputs)
                return [gr.update(), gr.update(), "❌ Name cannot be empty!", gr.update(), ""] + [None] * len(task_inputs)
            
            task_name_confirm.click(fn=create_new_task, inputs=[task_name_input],
                                   outputs=[task_name_input, task_name_confirm, task_list_status, task_list, task_current_name] + task_inputs)
            
            def delete_task_handler(task_name):
                if task_name:
                    status, entities = delete_entity(AVAILABLE_TASKS_FILE, task_name)
                    return [status, gr.update(choices=entities, value=None), ""] + [None] * len(task_inputs)
                return ["❌ No task selected!", gr.update(), ""] + [None] * len(task_inputs)
            
            task_delete_btn.click(fn=delete_task_handler, inputs=[task_list],
                                 outputs=[task_list_status, task_list, task_current_name] + task_inputs)
            
            def save_task_handler(current_name, *values):
                if not current_name:
                    return "❌ No task selected!", gr.update()
                status = save_config_values(AVAILABLE_TASKS_FILE, current_name, task_attributes, *values)
                return status, gr.update(choices=get_entity_list(AVAILABLE_TASKS_FILE), value=current_name)
            
            task_save_btn.click(fn=save_task_handler, inputs=[task_current_name] + task_inputs,
                               outputs=[task_status, task_list])
            
            # Refresh tasks list
            def refresh_tasks():
                entities = get_entity_list(AVAILABLE_TASKS_FILE)
                return gr.update(choices=entities, value=None)
            
            task_refresh_btn.click(fn=refresh_tasks, outputs=task_list)
        
        # ============= CREWS TAB =============
        with gr.Tab("🎯 Crews", id=2):
            gr.Markdown('<div class="section-header">🎯 Crew Configuration</div>')
            
            with gr.Row():
                # Left sidebar
                with gr.Column(scale=1, min_width=250):
                    gr.Markdown("### 📋 Crews")
                    crew_list = gr.Radio(choices=get_entity_list(CREWS_FILE), label="Select Crew", interactive=True)
                    
                    crew_refresh_btn = gr.Button("🔄 Refresh List", size="sm", variant="secondary")
                    
                    with gr.Row():
                        crew_new_btn = gr.Button("➕ New", size="sm", variant="secondary")
                        crew_delete_btn = gr.Button("🗑️ Delete", size="sm", variant="stop")
                    
                    crew_name_input = gr.Textbox(label="Crew Name", placeholder="e.g., email_crew", visible=False)
                    crew_name_confirm = gr.Button("✅ Create", visible=False, variant="primary", size="sm")
                    crew_list_status = gr.Textbox(label="", show_label=False, interactive=False, container=False)
                
                # Right side
                with gr.Column(scale=3):
                    gr.Markdown('<div class="info-box">💡 <strong>Tip:</strong> Select tasks from the checkboxes and assign agents to each task using the dropdowns below.</div>')
                    
                    crew_current_name = gr.Textbox(label="📝 Current Crew Name", interactive=False, value="")
                    
                    # Basic crew settings
                    crew_name_field = gr.Textbox(label="🏷️ Name", lines=1, info="The unique name identifier for this crew")
                    crew_process = gr.Dropdown(
                        label="🔄 Process", 
                        choices=["sequential", "hierarchical", "consensus"],
                        value="sequential",
                        info="The process type for task execution"
                    )
                    crew_verbose = gr.Checkbox(label="🔊 Verbose", info="Enable detailed logging during execution")
                    crew_memory = gr.Checkbox(label="🧠 Memory", info="Enable memory for the crew to remember across executions")
                    crew_max_rpm = gr.Number(label="⚡ Max Rpm", info="Maximum requests per minute to prevent rate limiting")
                    
                    gr.Markdown("### 📋 Task Configuration")
                    gr.Markdown("*Check the tasks to include and assign an agent to each:*")
                    
                    # Task selection with checkboxes
                    task_checkboxes = []
                    task_agent_dropdowns = []
                    
                    for task_name in available_tasks:
                        with gr.Row():
                            task_check = gr.Checkbox(label=f"Include: {task_name}", value=False)
                            task_agent = gr.Dropdown(
                                label=f"Agent for {task_name}",
                                choices=available_agents,
                                value=None,
                                interactive=True
                            )
                            task_checkboxes.append(task_check)
                            task_agent_dropdowns.append(task_agent)
                    
                    crew_save_btn = gr.Button("💾 Save Configuration", variant="primary", size="lg")
                    crew_status = gr.Textbox(label="", interactive=False, show_label=False, container=False)
            
            # Event handlers
            def load_selected_crew(crew_name):
                if not crew_name:
                    return [crew_name, "", "sequential", False, False, None] + [False, None] * len(task_checkboxes)
                
                try:
                    config = load_yaml(CREWS_FILE)
                    crew_config = config.get(crew_name, {})
                    
                    # Parse tasks and assignments
                    tasks_str = crew_config.get('tasks', '')
                    task_agents_str = crew_config.get('task_agents', '')
                    
                    selected_tasks = [t.strip() for t in tasks_str.split('\n') if t.strip()]
                    
                    # Parse task-agent assignments
                    task_agent_map = {}
                    for assignment in task_agents_str.split('\n'):
                        if ':' in assignment:
                            task, agent = assignment.strip().split(':', 1)
                            task_agent_map[task.strip()] = agent.strip()
                    
                    # Prepare output
                    result = [
                        crew_name,
                        crew_config.get('name', ''),
                        crew_config.get('process', 'sequential'),
                        crew_config.get('verbose', False),
                        crew_config.get('memory', False),
                        crew_config.get('max_rpm', None)
                    ]
                    
                    # Set checkboxes and dropdowns
                    for task_name in available_tasks:
                        is_selected = task_name in selected_tasks
                        assigned_agent = task_agent_map.get(task_name, None)
                        result.append(is_selected)
                        result.append(assigned_agent)
                    
                    return result
                except Exception as e:
                    print(f"Error loading crew: {e}")
                    return [crew_name, "", "sequential", False, False, None] + [False, None] * len(task_checkboxes)
            
            outputs_for_load = [crew_current_name, crew_name_field, crew_process, crew_verbose, crew_memory, crew_max_rpm]
            for i in range(len(task_checkboxes)):
                outputs_for_load.extend([task_checkboxes[i], task_agent_dropdowns[i]])
            
            crew_list.change(fn=load_selected_crew, inputs=[crew_list], outputs=outputs_for_load)
            
            crew_new_btn.click(fn=lambda: [gr.update(visible=True), gr.update(visible=True), ""],
                              outputs=[crew_name_input, crew_name_confirm, crew_name_input])
            
            def create_new_crew(name):
                if name and name.strip():
                    entities = get_entity_list(CREWS_FILE)
                    if name.strip() in entities:
                        return [gr.update(visible=False), gr.update(visible=False), f"❌ Crew '{name}' exists!",
                                gr.update(choices=entities, value=None), ""]
                    return [gr.update(visible=False), gr.update(visible=False), f"✅ Ready to configure: {name}",
                            gr.update(choices=entities + [name.strip()], value=name.strip()), name.strip()]
                return [gr.update(), gr.update(), "❌ Name cannot be empty!", gr.update(), ""]
            
            crew_name_confirm.click(fn=create_new_crew, inputs=[crew_name_input],
                                   outputs=[crew_name_input, crew_name_confirm, crew_list_status, crew_list, crew_current_name])
            
            def delete_crew_handler(crew_name):
                if crew_name:
                    status, entities = delete_entity(CREWS_FILE, crew_name)
                    return [status, gr.update(choices=entities, value=None), ""]
                return ["❌ No crew selected!", gr.update(), ""]
            
            crew_delete_btn.click(fn=delete_crew_handler, inputs=[crew_list],
                                 outputs=[crew_list_status, crew_list, crew_current_name])
            
            def save_crew_handler(current_name, crew_name, process, verbose, memory, max_rpm, *task_selections):
                if not current_name:
                    return "❌ No crew selected!", gr.update()
                
                # Build tasks and task_agents strings
                selected_tasks = []
                task_assignments = []
                
                for i in range(len(task_checkboxes)):
                    task_name = available_tasks[i]
                    is_selected = task_selections[i * 2]
                    agent_name = task_selections[i * 2 + 1]
                    
                    if is_selected:
                        selected_tasks.append(task_name)
                        if agent_name:
                            task_assignments.append(f"{task_name}:{agent_name}")
                
                # Build configuration
                crew_config = {
                    'name': crew_name if crew_name else current_name,
                    'process': process,
                }
                
                if verbose:
                    crew_config['verbose'] = verbose
                if memory:
                    crew_config['memory'] = memory
                if max_rpm:
                    crew_config['max_rpm'] = int(max_rpm)
                
                crew_config['tasks'] = '\n'.join(selected_tasks) if selected_tasks else ''
                crew_config['task_agents'] = '\n'.join(task_assignments) if task_assignments else ''
                
                # Save to file
                try:
                    config = load_yaml(CREWS_FILE)
                except:
                    config = {}
                
                config[current_name] = crew_config
                save_yaml(CREWS_FILE, config)
                
                return f"✅ Crew '{current_name}' saved successfully!", gr.update(choices=get_entity_list(CREWS_FILE), value=current_name)
            
            save_inputs = [crew_current_name, crew_name_field, crew_process, crew_verbose, crew_memory, crew_max_rpm]
            for i in range(len(task_checkboxes)):
                save_inputs.extend([task_checkboxes[i], task_agent_dropdowns[i]])
            
            crew_save_btn.click(fn=save_crew_handler, inputs=save_inputs, outputs=[crew_status, crew_list])
            
            def refresh_crews():
                entities = get_entity_list(CREWS_FILE)
                return gr.update(choices=entities, value=None)
            
            crew_refresh_btn.click(fn=refresh_crews, outputs=crew_list)
        
        # ============= TOOLS TAB =============
        with gr.Tab("🛠️ Tools", id=3):
            gr.Markdown('<div class="section-header">🔧 Tools Configuration</div>')
            gr.Markdown('<div class="info-box">💡 <strong>Coming Soon:</strong> Tool management with sidebar navigation will be available in the next update.</div>')
            
            gr.Markdown("""
            ### 📚 Tool Categories Reference:
            - **search**: Web search, document search, knowledge base queries
            - **api**: REST API calls, third-party integrations
            - **file**: File operations (read, write, process)
            - **computation**: Mathematical operations, data analysis
            - **custom**: Your own custom tool implementations
            """)
        
        # ============= RUN CREW TAB =============
        with gr.Tab("▶️ Run Crew", id=4):
            gr.Markdown('<div class="section-header">🚀 Execute CrewAI Workflow</div>')
            
            with gr.Row():
                # Top Left: Input and Controls
                with gr.Column(scale=1):
                    gr.Markdown("### 🎯 Select Crew")
                    selected_crew = gr.Dropdown(
                        choices=get_entity_list(CREWS_FILE),
                        label="Crew to Run",
                        value=None
                    )
                    
                    gr.Markdown("### 📝 Input")
                    gr.Markdown("""
                    **Format:** JSON object with key-value pairs
                    
                    **Example:**
                    ```json
                    {
                      "topic": "AI in Healthcare",
                      "content_type": "blog post",
                      "subject": "Machine Learning diagnostics",
                      "target_audience": "medical professionals"
                    }
                    ```
                    """)
                    crew_input = gr.Textbox(
                        label="Input for Crew (JSON format recommended)",
                        placeholder='{"input": "your text here"} or plain text for simple tasks',
                        lines=10,
                        value="""{
  "topic": "Artificial Intelligence in Modern Healthcare",
  "content_type": "comprehensive blog post",
  "subject": "AI-powered diagnostics and treatment",
  "target_audience": "healthcare professionals and medical students"
}"""
                    )
                    
                    run_btn = gr.Button("▶️ Run Crew", variant="primary", size="lg")
                    clear_btn = gr.Button("🗑️ Clear All", variant="secondary", size="sm")
                
                # Top Right: Final Output
                with gr.Column(scale=1):
                    gr.Markdown("### ✨ Final Output")
                    final_output = gr.Textbox(
                        label="Result",
                        placeholder="Final output will appear here...",
                        lines=10,
                        interactive=False
                    )
            
            # Bottom: Verbose Output
            with gr.Row():
                with gr.Column():
                    gr.Markdown("### 📊 Verbose Output & Logs")
                    verbose_output = gr.Textbox(
                        label="Execution Logs",
                        placeholder="Detailed execution logs and verbose output will appear here...",
                        lines=15,
                        interactive=False,
                        max_lines=20
                    )
            
            # Event handlers
            run_btn.click(
                fn=run_crew_from_config,
                inputs=[selected_crew, crew_input],
                outputs=[final_output, verbose_output]
            )
            
            clear_btn.click(
                fn=lambda: [None, "", "", ""],
                outputs=[selected_crew, crew_input, final_output, verbose_output]
            )


if __name__ == "__main__":
    app.launch(
        server_name="127.0.0.1",
        server_port=7861,
        share=False,
        show_error=True,
        css=custom_css,
        theme=gr.themes.Soft()
    )
