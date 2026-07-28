#include <stdio.h>

int main()
{
    int card[9], n, b, i;

    for(i=0; i<9; i++) scanf("%d", &card[i]);

    scanf("%d", &n);
    for( ; n; n--)
    {
        scanf("%d", &b);
        for(i=0; i<9; i++) if(b==card[i]) card[i]=0;
    }

    (card[0]+card[1]+card[2] && card[3]+card[4]+card[5] && card[6]+card[7]+card[8] && card[0]+card[3]+card[6] && card[1]+card[4]+card[7] && card[2]+card[5]+card[8] && card[0]+card[4]+card[8] && card[2]+card[4]+card[6])? printf("No"): printf("Yes");
    return 0;
}
