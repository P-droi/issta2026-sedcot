#include <stdio.h>

int main()
{
    char s[3][101];

    scanf("%s %s %s",s[0],s[1],s[2]);

    printf("A%cC\n",s[1][0]);
}