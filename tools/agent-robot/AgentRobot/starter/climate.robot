*** Settings ***
Documentation     Tests that are only prompts. Run: robot --outputdir results climate.robot
Library           AgentRobot
Test Setup        Press Device Key    home

*** Test Cases ***
Raise The Temperature
    Agent Do    On the home screen, find the Climate app and open it.
    ...         Then tap the button that raises the driver temperature once.
    ...         The driver temperature must be higher than before.

Raise The Temperature With Exact Values
    [Documentation]    The agent finds and reads, Robot Framework compares.
    Agent Click    the Climate app icon
    ${before} =    Agent Get    the driver temperature, only the number
    Agent Click    the button that raises the driver temperature
    ${after} =    Agent Get    the driver temperature, only the number
    Should Be True    ${after} > ${before}
    Agent Verify    The driver temperature is ${after}
