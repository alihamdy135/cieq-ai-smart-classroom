import { apiResponse, optionsResponse } from "@/lib/http";
import { getDb } from "@/lib/mongodb";
import { ApiError, errorResponse, requireRoomUser } from "@/lib/v1";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";

export async function GET(request: Request, context: { params: Promise<{ roomId: string; commandId: string }> }) {
  try {
    const { roomId, commandId } = await context.params;
    await requireRoomUser(request, roomId);
    const command = await (await getDb()).collection("commands").findOne({ room_id: roomId, command_id: commandId }, { projection: { command_id: 1, type: 1, status: 1, public_proposal_only: 1, expires_at: 1, created_at: 1, acknowledged_at: 1, actual_action: 1, actual_window_states: 1, note: 1 } });
    if (!command) throw new ApiError(404, "command_not_found", "Command was not found in this room.");
    return apiResponse({ command }, 200, request);
  } catch (error) { return errorResponse(request, error); }
}

export function OPTIONS(request: Request) { return optionsResponse(request); }
