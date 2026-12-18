# Local ComfyUI workflows

SKYNET talks to a ComfyUI server running on your own PC. It does not use a hosted generation API.

## Images

No workflow file is required for basic images. `creator.py` builds a standard Stable Diffusion checkpoint workflow automatically, using a checkpoint already installed in ComfyUI. If you have more than one checkpoint, set `SKYNET_COMFY_IMAGE_CHECKPOINT` to an exact installed filename.

## Videos

Video models and workflows differ. In ComfyUI, install a compatible text-to-video workflow and its required model weights, then choose **Save (API format)**. Set `SKYNET_VIDEO_WORKFLOW` to that JSON file, or use the SKYNET command `set video workflow C:\path\to\workflow_api.json`.

For the most reliable prompt substitution, edit the workflow's positive prompt field to contain `{{PROMPT}}` before saving the API-format JSON. SKYNET will replace this placeholder for each request and randomize exposed seed fields.

Model downloads can be large and their licenses vary. Review each model's license and hardware requirements before downloading. All outputs are saved to `generated_content/` and remain local unless you share them yourself.
