#include "JashoreGameModeBase.h"

#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "JashoreCharacter.h"
#include "JashoreHUD.h"
#include "JashoreWorld.h"

AJashoreGameModeBase::AJashoreGameModeBase()
{
	DefaultPawnClass = AJashoreCharacter::StaticClass();
	HUDClass = AJashoreHUD::StaticClass();
}

void AJashoreGameModeBase::BeginPlay()
{
	Super::BeginPlay();

	if (!bSpawnPrototypeWorld || !GetWorld())
	{
		return;
	}

	for (TActorIterator<AJashoreWorld> It(GetWorld()); It; ++It)
	{
		return;
	}

	FActorSpawnParameters SpawnParameters;
	SpawnParameters.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	GetWorld()->SpawnActor<AJashoreWorld>(
		AJashoreWorld::StaticClass(), FVector::ZeroVector, FRotator::ZeroRotator, SpawnParameters);
}

void AJashoreGameModeBase::HandleStartingNewPlayer(APlayerController* NewPlayer)
{
	Super::HandleStartingNewPlayer(NewPlayer);
	if (!NewPlayer)
	{
		return;
	}

	APawn* PlayerPawn = NewPlayer->GetPawn();
	if (PlayerPawn && PlayerPawn->GetActorLocation().IsNearlyZero())
	{
		// The fallback ground is at Z=0; start above it without overriding a
		// deliberately placed PlayerStart in an imported Jashore map.
		PlayerPawn->SetActorLocation(FVector(0.0f, 0.0f, 200.0f));
	}
}
