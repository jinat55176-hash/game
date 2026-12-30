#include "JashoreHUD.h"

#include "Engine/Engine.h"
#include "Engine/Font.h"
#include "GameFramework/PlayerController.h"
#include "JashoreCharacter.h"
#include "JashoreMissionComponent.h"

void AJashoreHUD::DrawHUD()
{
	Super::DrawHUD();

	APlayerController* OwningController = GetOwningPlayerController();
	if (!OwningController)
	{
		return;
	}

	AJashoreCharacter* Character = Cast<AJashoreCharacter>(OwningController->GetPawn());
	if (!Character || !Character->GetMissionComponent())
	{
		return;
	}

	UJashoreMissionComponent* Missions = Character->GetMissionComponent();
	const float Distance = Missions->GetDistanceToActiveMission();
	FString DistanceText = TEXT("Complete");
	if (Distance >= 0.0f)
	{
		DistanceText = FString::Printf(TEXT("%.1f m"), Distance / 100.0f);
	}

	const FString Lines[] = {
		TEXT("JASHORE OPEN WORLD PROTOTYPE"),
		FString::Printf(TEXT("Mission: %s"), *Missions->GetActiveMissionTitle().ToString()),
		FString::Printf(TEXT("Objective: %s"), *Missions->GetActiveMissionDescription().ToString()),
		FString::Printf(TEXT("Distance: %s  |  Score: %d  |  Completed: %d/%d"),
			*DistanceText, Missions->GetScore(), Missions->GetCompletedMissionCount(), Missions->GetTotalMissionCount()),
		Missions->GetStatusMessage().ToString(),
		TEXT("WASD move | Mouse look | Shift sprint | Space jump | E interact")
	};

	UFont* Font = GEngine ? GEngine->GetMediumFont() : nullptr;
	float Y = 20.0f;
	for (const FString& Line : Lines)
	{
		DrawText(FText::FromString(Line), FLinearColor::White, 20.0f, Y, Font, 1.0f);
		Y += 28.0f;
	}
}
