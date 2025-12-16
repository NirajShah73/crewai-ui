from dotenv import load_dotenv
import os
import yaml
from crewai import LLM, Agent, Task, Crew


class EmailDraftingCrew():
    """Professional Email Drafting Crew."""

    my_llm = LLM(model="gpt-4o-mini", temperature=0.7)
    
    def __init__(self):
        with open("config/agents.yaml", 'r') as f:
            self.agents_config = yaml.safe_load(f)
        with open("config/tasks.yaml", 'r') as f:
            self.tasks_config = yaml.safe_load(f)

    def get_email_assistant(self) -> Agent:
        return Agent(
            config=self.agents_config['email_assistant'],
            llm=self.my_llm
        )

    def get_email_task(self) -> Task:
        return Task(
            config=self.tasks_config['email_task'],
            agent=self.get_email_assistant()
        )
    
    def get_crew(self) -> Crew:
        return Crew(
            tasks=[self.get_email_task()],
            memory=True
        )
       
def main():
    load_dotenv()
    email_crew = EmailDraftingCrew()
    result = email_crew.get_crew().kickoff(
        inputs={"input" :"""
        hey there,
        just wanted to let u know that i cant make it to the meeting tomorrow cuz something came up. maybe we can do it next week or whatever. let me know when ur free.
        thanks
        """}
    )
    print(result)


# Expected output:
#call main function
if __name__ == "__main__":
    main()
