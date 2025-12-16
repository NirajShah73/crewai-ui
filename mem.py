from crewai.memory.long_term.long_term_memory import LongTermMemory
from crewai.utilities.paths import db_storage_path

# Create a long-term memory instance (no db_path parameter needed)
ltm = LongTermMemory()

# Search the memory
results = ltm.search("email")

print(f"Found {len(results)} results\n")

# Each result contains:
for i, result in enumerate(results, 1):
    print(f"--- Result {i} ---")
    print(f"Content: {result}")
    print()