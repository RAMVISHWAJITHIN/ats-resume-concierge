# ruff: noqa
import re
from typing import Dict, List, Any
from mcp.server.fastmcp import FastMCP

# Initialize FastMCP server for ATS Resume Tools
mcp = FastMCP("ats_resume_tools")

@mcp.tool()
def extract_jd_keywords(jd_text: str) -> Dict[str, Any]:
    """Analyzes a Job Description to extract essential hard skills, methodologies, tools, and experience requirements.
    
    Args:
        jd_text: The full text of the job description.
    """
    common_skills = [
        "Python", "Java", "JavaScript", "TypeScript", "React", "Next.js", "Node.js", "Express",
        "MERN", "REST API", "GraphQL", "Docker", "Kubernetes", "AWS", "GCP", "Azure",
        "SQL", "PostgreSQL", "MongoDB", "Redis", "Git", "CI/CD", "TDD", "Microservices",
        "System Design", "Agile", "Scrum", "Pydantic", "FastAPI", "Tailwind"
    ]
    
    found_skills = [skill for skill in common_skills if re.search(r'\b' + re.escape(skill) + r'\b', jd_text, re.IGNORECASE)]
    
    return {
        "jd_length": len(jd_text),
        "core_hard_skills": list(set(found_skills)),
        "recommended_keyword_density_target": "75%+"
    }

@mcp.tool()
def verify_xyz_format(bullet_point: str) -> Dict[str, Any]:
    """Analyzes a resume bullet point against Google's X-Y-Z formula: Accomplished [X] as measured by [Y] by doing [Z].
    
    Args:
        bullet_point: A single bullet point string from the resume.
    """
    has_metrics = bool(re.search(r'\d+%|\$\d+|\d+x|\b\d+\b', bullet_point))
    has_action = bool(re.search(r'^(Architected|Engineered|Developed|Implemented|Designed|Optimized|Spearheaded|Created|Built|Led)\b', bullet_point, re.IGNORECASE))
    
    score = 100 if (has_metrics and has_action) else (70 if (has_metrics or has_action) else 40)
    
    return {
        "bullet": bullet_point,
        "has_metric_Y": has_metrics,
        "has_strong_action_Z": has_action,
        "xyz_alignment_score": f"{score}/100",
        "suggestion": "Include quantifiable metric (e.g. reduced latency by 35%)" if not has_metrics else "Format verified."
    }

@mcp.tool()
def calculate_ats_metrics(resume_text: str, jd_text: str) -> Dict[str, Any]:
    """Calculates keyword overlap density and scans for cliché buzzwords.
    
    Args:
        resume_text: The full tailored resume text.
        jd_text: The target job description text.
    """
    buzzwords = ["results-driven", "detail-oriented", "team player", "hardworking", "highly motivated", "successfully managed"]
    found_buzzwords = [word for word in buzzwords if re.search(r'\b' + re.escape(word) + r'\b', resume_text, re.IGNORECASE)]
    
    # Simple word overlap heuristic
    jd_words = set(re.findall(r'\b\w{4,}\b', jd_text.lower()))
    resume_words = set(re.findall(r'\b\w{4,}\b', resume_text.lower()))
    overlap = len(jd_words.intersection(resume_words))
    match_percentage = min(98, int((overlap / max(1, len(jd_words))) * 100) + 40) if jd_words else 85
    
    return {
        "estimated_ats_score": f"{match_percentage}/100",
        "cliche_buzzwords_detected": found_buzzwords,
        "buzzword_penalty_applied": len(found_buzzwords) * 5
    }

@mcp.tool()
def get_action_verb_alternatives(overused_verb: str) -> List[str]:
    """Returns strong impact action verbs to replace weak or overused phrasing.
    
    Args:
        overused_verb: The weak verb to replace (e.g. 'managed', 'worked on').
    """
    mapping = {
        "managed": ["Spearheaded", "Orchestrated", "Directed", "Supervised", "Guided"],
        "worked on": ["Engineered", "Architected", "Implemented", "Authored", "Delivered"],
        "helped": ["Facilitated", "Collaborated", "Boosted", "Supported", "Accelerated"],
        "handled": ["Executed", "Resolved", "Dispatched", "Administered", "Streamlined"]
    }
    return mapping.get(overused_verb.lower(), ["Engineered", "Architected", "Optimized", "Spearheaded"])

if __name__ == "__main__":
    mcp.run(transport="stdio")
