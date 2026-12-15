
from agent.memory import (
    initialize_memory,
    create_session,
    save_message,
    get_history,
    get_sessions,
    get_message_count
)

print("\n===== NEXUS MEMORY TEST =====")

# 1. Initialize memory tables
initialize_memory()

# 2. Create a conversation
session_id = create_session("Nexus memory test")

print("\nSession created:", session_id)

# 3. Save a user message
save_message(
    session_id,
    {
        "role": "user",
        "content": "My company is ABC Technologies."
    }
)

# 4. Save an assistant response
save_message(
    session_id,
    {
        "role": "assistant",
        "content": "Understood. Your company is ABC Technologies."
    }
)

# 5. Retrieve conversation history
history = get_history(session_id)

print("\nSAVED CONVERSATION:")

for message in history:
    print(message["role"], ":", message["content"])

# 6. Verify message count
print("\nMessage count:", get_message_count(session_id))

# 7. Verify saved sessions
print("\nSaved sessions:")

for session in get_sessions():
    print(session)

print("\n===== MEMORY TEST COMPLETED =====")
