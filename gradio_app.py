"""
Medicore AI - Main Application
The web interface that ties everything together.

This uses Gradio to create a simple web UI where patients can:
1. Record their medical question via microphone
2. Upload a medical image
3. Get AI analysis back (text + voice)

IMPORTANT: This is for education ONLY. Not real medical advice!
"""

import os
from dotenv import load_dotenv
from datetime import datetime
import time

# Load API keys from .env file in Configuration folder
load_dotenv("Configuration/.env")

import gradio as gr
from brain_of_the_doctor import encode_image, analyze_image_with_query
from voice_of_the_patient import transcribe_with_groq
from voice_of_the_doctor import text_to_speech_with_elevenlabs
from utils.logger import setup_logger
from utils.consultation_logger import consultation_logger  # New!

logger = setup_logger(__name__)

# Medical disclaimer (legal requirement!)
DISCLAIMER = """
⚠️ **IMPORTANT** ⚠️

This is for **educational purposes ONLY**. This is NOT real medical advice.
Always see a real doctor for medical questions. In an emergency, call your local emergency number.
"""

# Instructions for the AI on how to respond
# We tell it to act like a doctor, be concise, and sound human (not robotic)
DOCTOR_INSTRUCTIONS = """You're a doctor. Look at this image and the patient's question.
Give a quick diagnosis and suggest remedies if needed. Be conversational - talk like a real doctor, 
not an AI. Keep it short (max 2 sentences). Start your answer immediately, no preamble.
Say "With what I see..." not "In the image I see..."."""


def process_inputs(audio_file, image_file):
    """
    Main processing function - handles the entire consultation flow.
    
    Steps:
    1. Check if we have both audio and image
    2. Convert audio to text (speech-to-text)
    3. Encode the image for the AI
    4. Send both to vision AI for analysis
    5. Convert AI response to audio (text-to-speech)
    
    Returns: (transcribed_text, ai_response, audio_file)
    """
    
    transcription_text = ""
    doctor_response = ""
    audio_response_path = None
    
    # Track response time
    start_time = time.time()
    
    try:
        logger.info("=" * 50)
        logger.info("NEW PATIENT CONSULTATION")
        logger.info("=" * 50)
        
        # Step 1: Make sure we got both inputs
        if not audio_file:
            warning = "⚠️ No audio. Please record your question first."
            logger.warning("Missing audio input")
            return warning, "", None
        
        if not image_file:
            warning = "⚠️ No image. Please upload a medical image."
            logger.warning("Missing image input")
            return "", warning, None
        
        # Step 2: Convert speech to text
        logger.info("Step 1/4: Converting speech to text...")
        success, result = transcribe_with_groq(
            audio_filepath=audio_file,
            stt_model="whisper-large-v3",  # Best accuracy
            GROQ_API_KEY=os.environ.get("GROQ_API_KEY")
        )
        
        if not success:
            logger.error(f"Speech recognition failed: {result}")
            return f"❌ Couldn't understand speech: {result}", "", None
        
        transcription_text = result
        logger.info(f"✓ You said: '{transcription_text}'")
        
        # Step 3: Prepare the image for AI
        logger.info("Step 2/4: Encoding image...")
        try:
            encoded_image = encode_image(image_file)
            logger.info("✓ Image ready")
        except Exception as e:
            error = f"❌ Image problem: {str(e)}"
            logger.error(error)
            return transcription_text, error, None
        
        # Step 4: Get AI diagnosis
        logger.info("Step 3/4: Getting AI diagnosis...")
        full_question = DOCTOR_INSTRUCTIONS + "\n\nPatient asked: " + transcription_text
        
        success, ai_answer = analyze_image_with_query(
            query=full_question,
            encoded_image=encoded_image,
            model="meta-llama/llama-4-scout-17b-16e-instruct"  # Llama 4 Scout - current vision model on Groq
        )
        
        if not success:
            logger.error(f"AI analysis failed: {ai_answer}")
            return transcription_text, f"❌ AI error: {ai_answer}", None
        
        doctor_response = ai_answer
        logger.info(f"✓ AI responded ({len(doctor_response)} characters)")
        
        # Step 5: Make the AI speak back
        logger.info("Step 4/4: Creating voice response...")
        audio_output = "final.mp3"
        
        success, audio_file_path = text_to_speech_with_elevenlabs(
            input_text=doctor_response,
            output_filepath=audio_output,
            play_audio=False  # Gradio handles playback
        )
        
        if success:
            audio_response_path = audio_file_path
            logger.info(f"✓ Voice created: {audio_response_path}")
        else:
            logger.warning(f"Voice creation failed (not critical): {audio_file_path}")
            # Continue without audio - text response is what matters
        
        # Calculate response time
        response_time = time.time() - start_time
        
        # LOG TO CSV - Save all consultation data!
        consultation_logger.log_consultation(
            user_audio=audio_file,
            user_transcription=transcription_text,
            medical_image=image_file,
            ai_diagnosis=doctor_response,
            doctor_audio=audio_response_path,
            response_time=response_time
        )
        logger.info(f"✓ Consultation logged to CSV (Response time: {response_time:.2f}s)")
        
        logger.info("=" * 50)
        logger.info("CONSULTATION COMPLETE ✓")
        logger.info("=" * 50)
        
        return transcription_text, doctor_response, audio_response_path
        
    except Exception as e:
        error = f"❌ Unexpected error: {str(e)}"
        logger.error(f"Unexpected error: {str(e)}", exc_info=True)
        return transcription_text or error, doctor_response or error, None


# Build the web interface
with gr.Blocks(title="Medicore AI") as app:
    # Header
    gr.Markdown("# 🏥 Medicore AI")
    gr.Markdown("### Your 24/7 AI health assistant")
    gr.Markdown("**Created by: Parth B. Mistry**")
    
    # Disclaimer (collapsible so it doesn't take up space)
    with gr.Accordion("⚠️ READ THIS FIRST - Medical Disclaimer", open=False):
        gr.Markdown(DISCLAIMER)
    
    gr.Markdown("---")
    
    # Instructions
    gr.Markdown("### How to use:")
    gr.Markdown("1. 🎤 Record your question")
    gr.Markdown("2. 📸 Upload medical image")
    gr.Markdown("3. 🤖 Click Analyze")
    gr.Markdown("4. 🔊 Get your answer")
    
    # Main interface - two columns
    with gr.Row():
        # Left: Inputs
        with gr.Column():
            audio_input = gr.Audio(
                sources=["microphone"], 
                type="filepath",
                label="🎤 Your Question"
            )
            image_input = gr.Image(
                type="filepath",
                label="📸 Medical Image"
            )
            analyze_btn = gr.Button("🔍 Analyze", variant="primary", size="lg")
        
        # Right: Outputs
        with gr.Column():
            text_output = gr.Textbox(
                label="📝 What You Said",
                placeholder="Your question will appear here...",
                lines=3
            )
            diagnosis_output = gr.Textbox(
                label="🩺 Doctor's Analysis",
                placeholder="AI diagnosis will appear here...",
                lines=6
            )
            audio_output = gr.Audio(
                label="🔊 Voice Response",
                type="filepath"
            )
    
    gr.Markdown("---")
    gr.Markdown("**Tech:** Groq AI • ElevenLabs Voice • Gradio")
    
    # Wire up the button
    analyze_btn.click(
        fn=process_inputs,
        inputs=[audio_input, image_input],
        outputs=[text_output, diagnosis_output, audio_output]
    )


# Launch the app
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("STARTING MEDICORE AI")
    logger.info("=" * 60)
    
    # Check if we have the needed API keys
    groq_key = os.environ.get("GROQ_API_KEY")
    eleven_key = os.environ.get("ELEVENLABS_API_KEY")
    
    if not groq_key:
        logger.warning("⚠️ Missing GROQ_API_KEY - check your .env file!")
    else:
        logger.info("✓ Groq API key found")
    
    if not eleven_key:
        logger.warning("⚠️ No ElevenLabs key - will use free gTTS voice")
    else:
        logger.info("✓ ElevenLabs API key found")
    
    logger.info("Launching web interface...")
    app.launch(
        debug=True,  # Show detailed errors
        share=False,  # Don't create public link
        server_name="0.0.0.0",  # Required for Hugging Face Spaces!
        server_port=7860,  # Standard Gradio port
        theme=gr.themes.Soft()  # Nice soft theme (moved here for Gradio 6.0)
    )
