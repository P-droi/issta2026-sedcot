#include <stdio.h>

int main(void) {
    int S, W;
    scanf("%i %i", &S, &W);
    if (S > W) printf("safe\n");
    else printf("unsafe\n");
}