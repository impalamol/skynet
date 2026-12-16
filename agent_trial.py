"""One-off check: the agent's thinking brain (qwen3:4b) plans and runs a real goal, outside the app.
Free tools only (web search, reading, notes); nothing needing Creator's Yes runs. Goals list untouched."""
import json, sys, time
import agent

ag = agent.Agent(app=None)
goal = {"id": 0, "goal": "find today's top 3 AI news stories and write me a short note", "steps": []}
print("thinking model:", ag.model()[0], flush=True)
for n in range(8):
    t0 = time.time()
    try:
        act = ag.ask_model(goal)
    except Exception as e:
        print(f"step {n + 1}: MODEL ERROR {e}", flush=True)
        break
    dt = time.time() - t0
    tool, args = act.get("tool", ""), act.get("args") or {}
    print(f"\nstep {n + 1} ({dt:.1f}s) thought: {str(act.get('thought'))[:200]}", flush=True)
    print(f"  tool: {tool} {json.dumps(args, ensure_ascii=False)[:200]}", flush=True)
    if tool == "finish":
        print("  FINISHED:", str(args)[:600], flush=True)
        break
    t = ag.tools.get(tool)
    if t is not None and t.level == "free" and any(st["tool"] == tool and st["args"] == args for st in goal["steps"]):
        res = "You already did exactly this. Do something different, or finish."
    elif t is None:
        res = f"Unknown tool {tool}."
    elif t.level != "free" or tool == "add_goal":
        res = "Not run in this trial (needs Yes or not allowed)."
    else:
        try:
            res = str(t.fn(**{k: v for k, v in args.items() if k in [a.strip() for a in t.args.split(',') if a.strip()]}))
        except Exception as e:
            res = f"Tool error: {e}"
    print("  result:", res[:300].replace("\n", " "), flush=True)
    goal["steps"].append({"tool": tool, "args": args, "result": res})
print("\nTRIAL DONE", flush=True)
