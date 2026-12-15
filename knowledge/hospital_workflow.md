# Smart Bed Management: how this hospital system works

This document describes the procedures built into the Smart Hospital Bed Management System itself.
It is not medical guidance.

## Roles and who may do what
Reception staff register patients and record the complaint and vitals at the counter. Reception staff cannot decide where a patient goes.
Nurses and doctors confirm the decision: outpatient or day-care, ward admission, or emergency and high-dependency care.
Only a doctor can discharge a patient, change the diagnosis, and write updates that the family can read.
The bed manager and nurses mark a bed as clean after it has been cleaned.
Nurses, the bed manager and reception staff mark that a patient has arrived at the reserved bed.

## Bed states
Every bed is in exactly one state: free, reserved, occupied, or cleaning.
A free bed can be reserved for a new patient.
A reserved bed is held for one patient who is on the way.
An occupied bed has a patient in it.
A bed under cleaning cannot be used until a nurse or the bed manager marks it clean.

## Reserving a bed
When a nurse or doctor confirms a ward admission or an emergency, the system reserves a bed immediately, before the patient walks anywhere.
Ward admissions go to the yellow zone. Emergency and high-dependency patients go to the red zone. Outpatient and day-care patients need no bed and are sent to the green zone.
Where a zone has separate male and female wards, the patient is placed in the ward that matches their sex.
The slip shows the colour zone, floor, ward, room number, bed number and simple walking directions.
The patient must go straight to the reserved bed and must not be sent to any other room.

## Reservation time limit
A reserved bed is held for 15 minutes.
If the patient does not arrive within 15 minutes, the bed is released automatically and becomes free again.
The reservation is then cancelled and a new bed request is needed.
Staff can also cancel a reservation by hand if the patient is not coming.

## After the patient arrives
When the patient reaches the bed, a nurse marks the patient as arrived and the bed becomes occupied.
When a doctor discharges the patient, the bed does not become free straight away. It moves to cleaning.
After cleaning, a nurse or the bed manager marks the bed clean and it becomes free again.

## Family access
A family member can only get a login after consent is recorded.
The family sees the bed location, the doctor in charge, a low, medium or high level, and messages written by the doctor.
The family never sees raw numbers or percentages. Every family visit is recorded in a view log.

## Decision support
Any score or suggestion shown by the system is decision support only.
A nurse or doctor confirms the final decision for every patient.
