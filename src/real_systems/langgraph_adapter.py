"""Native LangGraph calibration for a tool-call superstep and checkpoint storage."""
from langchain_core.messages import AIMessage
from langgraph.checkpoint.base import BaseCheckpointSaver, empty_checkpoint
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode


def run_tool_batch(tools, calls, *, saver: BaseCheckpointSaver, thread):
    graph=StateGraph(MessagesState)
    graph.add_node("tools",ToolNode(tools,handle_tool_errors=False))
    graph.add_edge(START,"tools")
    graph.add_edge("tools",END)
    compiled=graph.compile(checkpointer=saver)
    config={"configurable":{"thread_id":thread}}
    message=AIMessage(content="",tool_calls=calls)
    result=compiled.invoke({"messages":[message]},config)
    saved=compiled.get_state(config)
    if saved.values["messages"]!=result["messages"]:
        raise ValueError("LangGraph restored a different message sequence")
    return result["messages"][1:]


def save_staged(saver:BaseCheckpointSaver,workflow,state,thread):
    frame=empty_checkpoint()
    channel="staged_snapshot"
    frame["channel_values"]={channel:workflow.snapshot(state)}
    frame["channel_versions"]={channel:"1"}
    config={"configurable":{"thread_id":thread,"checkpoint_ns":"staged"}}
    return saver.put(config,frame,{"source":"input","step":0,"parents":{}},{channel:"1"})


def restore_staged(saver,workflow,config):
    record=saver.get_tuple(config)
    if record is None:
        raise KeyError("Missing graph checkpoint")
    return workflow.restore(record.checkpoint["channel_values"]["staged_snapshot"])
