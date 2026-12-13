# Final Project Reflection — TeamTrack

## 1. What You Misjudged

In my original proposal, I stated that access would be restricted based on user roles and record ownership. One thing I underestimated was how complicated it would be to implement the different access restrictions throughout the application. I understood from my experience as a supervisor what information employees and supervisors should have access to, but I did not realize how much would go into enforcing those restrictions within each section of the portal.

It became increasingly apparent throughout development, particularly during Phase 8, when I implemented employee transfers, deactivation, and reactivation. I had to consider not only who could access certain records, but also how those permissions would change when an employee transferred to another supervisor or became inactive. I also had to consider how to preserve historical records while maintaining appropriate access restrictions.

This can be seen in PROMPTS.md, particularly prompts 100–103, and commit 2f37cc1. The final application demonstrates that authorization is much more involved than simply assigning a user a role. Each workflow required careful consideration, implementation, and verification to ensure that users could only access and interact with the information they were authorized to.

## 2. When You Overrode the Agent

During Phase 8, I redirected the agent regarding how employee deactivation should affect existing login sessions. During verification, the agent discovered that an employee's previous login session could become usable again if their account was reactivated. I decided that preventing access while the account was inactive was not sufficient and requested that all existing login sessions for that employee be terminated upon deactivation.

My reasoning was that if an employee is no longer employed with the company, they no longer need access to their training history, coaching records, development goals, or calendars. From a security standpoint, a terminated employee should not be able to continue access to company systems or information. I also wanted to ensure that if an employee was rehired and their account was reactivated, they would be required to log in again rather than regain access through a previous session.

This decision is documented in PROMPTS.md, specifically prompts 100–103, and commit 2f37cc1. Although terminating existing sessions was not part of the original PRD, I felt it was necessary for the application to function securely in a realistic business environment. Additional automated tests were implemented to verify this behavior.

## 3. Your Least Confident Area

The area I am least confident about is preparing TeamTrack for production and understanding what would be necessary to securely implement it within an actual company. Although I have a functioning application that has been thoroughly tested in a local development environment, I understand that there would be additional requirements and security considerations when working with real employee information.

For example, the Configuration section of my README.md identifies several settings that would need to be changed before deploying the application, including SECRET_KEY, DEBUG, and ALLOWED_HOSTS. I would also need to gain a better understanding of database security, secure file storage, hosting, backups, and how to maintain the application once it is being actively used.

If given more time, I would research production deployment requirements for Django applications and determine what additional security measures would be necessary to protect confidential employee information. I would also want to evaluate how well the application performs with a larger number of employees and supervisors before considering it ready for actual company use.

## 4. Then and Now

One of the biggest differences between my earlier assignments and my final project was my approach to verification. During my Book Catalog assignment, my verification was primarily focused on ensuring that the required functionality worked and that the automated tests passed. For example, I encountered a failed test because one of the expected books was missing from the catalog.

With TeamTrack, I took a much more thorough approach to verification. Rather than simply relying on Claude to tell me that the functionality worked or that the automated tests passed, I manually tested the application throughout each phase of development. I tested different user roles, access restrictions, invalid data entry, and different scenarios that could occur when using the application.

One specific example was Phase 7, when I verified scheduling conflicts, session cancellation, attendance, and access restrictions. These verification results are documented in PROMPTS.md and commit 4463ae8.

This project helped me understand that passing automated tests does not necessarily mean an application meets all of my expectations. Manually interacting with the application allowed me to evaluate it from the perspective of its intended users and identify areas that needed improvement before moving forward.
