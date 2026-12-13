"""Official careers pages reviewed on 2026-12-11. Only named feeds are fetched."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    name: str
    website: str
    careers: str
    ats: str = "Unverified"
    board: str = ""


COMPANIES = (
    Company("HackerRank", "hackerrank.com", "https://job-boards.greenhouse.io/hackerrank/", "Greenhouse", "hackerrank"),
    Company("Enterpret", "enterpret.com", "https://job-boards.greenhouse.io/enterpret", "Greenhouse", "enterpret"),
    Company("Razorpay", "razorpay.com", "https://job-boards.greenhouse.io/razorpaysoftwareprivatelimited", "Greenhouse", "razorpaysoftwareprivatelimited"),
    Company("Drivetrain", "drivetrain.ai", "https://jobs.lever.co/drivetrain", "Lever", "drivetrain"),
    Company("Karya", "karya.in", "https://job-boards.greenhouse.io/karya", "Greenhouse", "karya"),
    Company("Wayground", "wayground.com", "https://jobs.lever.co/Wayground", "Lever", "Wayground"),
    Company("Merkle Science", "merklescience.com", "https://jobs.lever.co/merklescience", "Lever", "merklescience"),
    Company("Portcast", "portcast.io", "https://jobs.lever.co/portcast", "Lever", "portcast"),
    Company("Black Duck", "blackduck.com", "https://job-boards.greenhouse.io/blackduck", "Greenhouse", "blackduck"),
    Company("DeepIntent", "deepintent.com", "https://job-boards.greenhouse.io/deepintent", "Greenhouse", "deepintent"),
    Company("NK Securities Research", "nksecurities.com", "https://job-boards.eu.greenhouse.io/nksecuritiesresearch", "Greenhouse", "nksecuritiesresearch"),
    Company("Stripe", "stripe.com", "https://job-boards.greenhouse.io/stripe", "Greenhouse", "stripe"),
    Company("TrueFoundry", "truefoundry.com", "https://job-boards.greenhouse.io/truefoundry", "Greenhouse", "truefoundry"),
    Company("CLO Virtual Fashion", "clo3d.com", "https://jobs.lever.co/clovirtualfashion", "Lever", "clovirtualfashion"),
    Company("CRED", "cred.club", "https://jobs.lever.co/cred", "Lever", "cred"),
    Company("Hevo Data", "hevodata.com", "https://jobs.lever.co/hevodata", "Lever", "hevodata"),
    Company("Weekday", "weekday.works", "https://jobs.lever.co/weekdayworks", "Lever", "weekdayworks"),
    Company("AQR Capital Management", "aqr.com", "https://job-boards.greenhouse.io/aqr", "Greenhouse", "aqr"),
    Company("ClearView Healthcare Partners", "clearviewhcp.com", "https://job-boards.greenhouse.io/clearviewhealthcarepartners", "Greenhouse", "clearviewhealthcarepartners"),
    Company("Netradyne", "netradyne.com", "https://job-boards.greenhouse.io/netradyne", "Greenhouse", "netradyne"),
    Company("Prodigal", "prodigaltech.com", "https://job-boards.greenhouse.io/prodigal", "Greenhouse", "prodigal"),
    Company("Rhombus Power", "rhombuspower.com", "https://job-boards.greenhouse.io/rhombuspower", "Greenhouse", "rhombuspower"),
    Company("Sigmoid", "sigmoid.com", "https://job-boards.greenhouse.io/sigmoid", "Greenhouse", "sigmoid"),
    Company("Aera Technology", "aeratechnology.com", "https://jobs.lever.co/aeratechnology", "Lever", "aeratechnology"),
    Company("Google", "google.com", "https://www.google.com/about/careers/applications/students/"),
    Company("TCS", "tcs.com", "https://www.tcs.com/careers/india"),
    Company("Infosys", "infosys.com", "https://www.infosys.com/careers/"),
    Company("IBM", "ibm.com", "https://www.ibm.com/careers"),
    Company("Wipro", "wipro.com", "https://careers.wipro.com/"),
    Company("Accenture", "accenture.com", "https://www.accenture.com/in-en/careers"),
    Company("Microsoft", "microsoft.com", "https://careers.microsoft.com/"),
    Company("Atlassian", "atlassian.com", "https://www.atlassian.com/company/careers"),
)
